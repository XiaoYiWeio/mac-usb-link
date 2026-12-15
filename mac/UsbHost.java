package com.genymobile.gnirehtet.relay;

import java.io.*;
import java.net.*;
import java.nio.*;
import java.nio.channels.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.TimeUnit;

/** Local-only adapter around the unmodified Gnirehtet 2.5.1 client and its TCP/UDP stack. */
public final class UsbHost {
    static InetAddress[] resolvers;
    private static final int DNS1 = 0xc0000235, DNS2 = 0xc0000236;
    static boolean allowed(ConnectionId id) {
        int ip = id.getDestinationIp();
        if (ip == DNS1 || ip == DNS2)
            return id.getDestinationPort() == 53;
        int a = ip >>> 24, b = (ip >>> 16) & 255;
        // Don't expose the Mac's loopback, LAN, carrier NAT or link-local services to apps.
        return a > 0 && a < 224 && a != 10 && a != 127 && !(a == 192 && b == 168) && !(a == 169 && b == 254)
            && !(a == 172 && b >= 16 && b <= 31) && !(a == 100 && b >= 64 && b <= 127);
    }
    static InetAddress destination(int ip) {
        if (ip == DNS1 || ip == DNS2)
            return resolvers[ip == DNS1 ? 0 : 1];
        return Net.toInetAddress(ip);
    }
    static final class Hello implements SelectionHandler {
        final SocketChannel ch;
        final ByteBuffer bytes = ByteBuffer.allocate(64);
        final long expiry = System.nanoTime() + TimeUnit.SECONDS.toNanos(4);
        final byte[] expected;
        final List<Client> live;
        Hello(SocketChannel c, byte[] token, List<Client> live) {
            ch = c;
            expected = token;
            this.live = live;
        }
        public void onReady(SelectionKey key) {
            try {
                if (ch.read(bytes) < 0) {
                    ch.close();
                    return;
                }
                if (bytes.hasRemaining())
                    return;
                if (!MessageDigest.isEqual(bytes.array(), expected) || live.size() >= 3) {
                    ch.close();
                    return;
                }
                live.add(new Client(key.selector(), ch, live::remove));
            } catch (IOException e) {
                try {
                    ch.close();
                } catch (IOException ignored) {
                }
            }
        }
    }
    public static void main(String[] argv) throws Exception {
        Path file = Path.of(argv[0]);
        byte[] token = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.US_ASCII))
                           .readLine()
                           .getBytes(StandardCharsets.US_ASCII);
        if (token.length != 64)
            throw new IllegalArgumentException();
        resolvers = new InetAddress[] {InetAddress.getByName(argv[1]), InetAddress.getByName(argv[2])};
        List<Client> live = new ArrayList<>();
        try (Selector selector = Selector.open();
             ServerSocketChannel listener = ServerSocketChannel.open(StandardProtocolFamily.UNIX)) {
            listener.bind(UnixDomainSocketAddress.of(file));
            listener.configureBlocking(false);
            listener.register(selector, SelectionKey.OP_ACCEPT);
            long cleanup = System.nanoTime();
            while (true) {
                selector.select(3000);
                for (SelectionKey key : selector.selectedKeys()) {
                    if (!key.isValid())
                        continue;
                    if (key.isAcceptable()) {
                        SocketChannel child = listener.accept();
                        if (child != null) {
                            child.configureBlocking(false);
                            child.register(selector, SelectionKey.OP_READ, new Hello(child, token, live));
                        }
                    } else
                        ((SelectionHandler) key.attachment()).onReady(key);
                }
                selector.selectedKeys().clear();
                long now = System.nanoTime();
                if (now - cleanup > TimeUnit.SECONDS.toNanos(4)) {
                    for (SelectionKey key : selector.keys()) {
                        if (key.attachment() instanceof Hello hello && now > hello.expiry)
                            key.channel().close();
                    }
                    for (Client c : live) c.cleanExpiredConnections();
                    cleanup = now;
                }
            }
        } finally {
            Files.deleteIfExists(file);
        }
    }
}
