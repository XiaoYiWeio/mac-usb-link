package local.usb.maclink;

import android.app.*;
import android.content.*;
import android.net.*;
import android.os.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicBoolean;

public final class Link extends VpnService {
    static volatile boolean up, opening;
    static volatile long sent, received, since;
    static volatile String error = "";
    private static final String CHANNEL = "usb";
    private final Handler main = new Handler(Looper.getMainLooper());
    private volatile Session current;

    private Notification notification() {
        NotificationManager nm = getSystemService(NotificationManager.class);
        nm.createNotificationChannel(
            new NotificationChannel(CHANNEL, "有线共享", NotificationManager.IMPORTANCE_LOW));
        int fixed = PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT;
        Intent stop = new Intent(this, Link.class).setAction("stop");
        int icon = getResources().getIdentifier("status", "drawable", getPackageName());
        return new Notification.Builder(this, CHANNEL)
            .setSmallIcon(icon)
            .setContentTitle("Mac 上网")
            .setContentText("正在通过 USB 共享网络")
            .setOngoing(true)
            .setContentIntent(PendingIntent.getActivity(this, 0, new Intent(this, Main.class), fixed))
            .addAction(
                new Notification.Action.Builder(null, "断开", PendingIntent.getService(this, 1, stop, fixed))
                    .build())
            .build();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null || !"start".equals(intent.getAction())) {
            release();
            stopSelf();
            return START_NOT_STICKY;
        }
        String key = Cable.prefs(this).getString("ticket", "");
        if (current != null && current.key.equals(key))
            return START_NOT_STICKY;
        release();
        error = "";
        try {
            startForeground(11, notification());
            if (VpnService.prepare(this) != null)
                throw new IllegalStateException("vpn");
            opening = true;
            current = new Session(key);
            new Thread(current, "USB-down").start();
        } catch (RuntimeException e) {
            error = "无法启动，请在本页重新连接";
            release();
            stopSelf();
        }
        return START_NOT_STICKY;
    }

    private void release() {
        Session old = current;
        current = null;
        up = false;
        opening = false;
        if (old != null)
            old.shutdown();
        stopForeground(STOP_FOREGROUND_REMOVE);
    }
    @Override
    public void onDestroy() {
        release();
        super.onDestroy();
    }
    @Override
    public void onRevoke() {
        Cable.prefs(this).edit().putBoolean("armed", false).apply();
        main.post(() -> {
            error = "系统 VPN 已断开";
            release();
            stopSelf();
        });
    }

    private final class Session implements Runnable {
        final String key;
        final AtomicBoolean closed = new AtomicBoolean();
        final LocalSocket socket = new LocalSocket();
        ParcelFileDescriptor vpn;
        Session(String k) {
            key = k;
        }
        private void checked() throws IOException {
            if (closed.get() || current != this)
                throw new IOException();
        }
        @Override
        public void run() {
            boolean started = false;
            try {
                if (key.length() != 64)
                    throw new IOException();
                socket.connect(new LocalSocketAddress(Cable.SOCKET));
                if (socket.getPeerCredentials().getUid() != 2000)
                    throw new IOException();
                socket.setSoTimeout(3500);
                OutputStream tx = socket.getOutputStream();
                tx.write(key.getBytes(StandardCharsets.US_ASCII));
                DataInputStream rx =
                    new DataInputStream(new BufferedInputStream(socket.getInputStream(), 65536));
                rx.readInt(); // Gnirehtet session id, sent only after Mac accepts this attachment
                socket.setSoTimeout(0);
                checked();
                Builder builder = new Builder()
                                      .setSession("Mac 上网 · USB")
                                      .setMtu(16384)
                                      .addAddress("10.254.93.2", 32)
                                      .addRoute("0.0.0.0", 0)
                                      .addDnsServer("192.0.2.53")
                                      .addDnsServer("192.0.2.54")
                                      .setMetered(false)
                                      .setBlocking(true)
                                      .setConfigureIntent(PendingIntent.getActivity(Link.this, 5,
                                          new Intent(Link.this, Main.class), PendingIntent.FLAG_IMMUTABLE));
                final FileInputStream outgoing;
                final FileOutputStream incoming;
                synchronized (this) {
                    checked();
                    vpn = builder.establish();
                    if (vpn == null)
                        throw new IOException();
                    outgoing = new FileInputStream(vpn.getFileDescriptor());
                    incoming = new FileOutputStream(vpn.getFileDescriptor());
                }
                started = true;
                main.post(() -> {
                    if (current == this && !closed.get()) {
                        sent = received = 0;
                        since = SystemClock.elapsedRealtime();
                        opening = false;
                        up = true;
                    }
                });
                new Thread(() -> {
                    try {
                        byte[] packet = new byte[65536];
                        while (!closed.get()) {
                            int size = outgoing.read(packet);
                            if (size < 0)
                                break;
                            if (size < 20 || ((packet[0] & 255) >>> 4) != 4)
                                continue;
                            int protocol = packet[9] & 255;
                            if (protocol != 6 && protocol != 17)
                                continue;
                            tx.write(packet, 0, size);
                            if (current == this)
                                sent += size;
                        }
                    } catch (IOException ignored) {
                    } finally {
                        shutdown();
                    }
                }, "USB-up").start();
                byte[] packet = new byte[65536];
                while (!closed.get()) {
                    rx.readFully(packet, 0, 4);
                    int length = (packet[2] & 255) * 256 + (packet[3] & 255);
                    if ((packet[0] & 255) >>> 4 != 4 || length < 20)
                        throw new IOException();
                    rx.readFully(packet, 4, length - 4);
                    incoming.write(packet, 0, length);
                    if (current == this)
                        received += length;
                }
            } catch (IOException | RuntimeException ignored) {
            } finally {
                shutdown();
                String result = started ? "USB 连接已断开" : "未连上 Mac，请检查数据线与 USB 调试";
                main.post(() -> {
                    if (current == this) {
                        error = result;
                        release();
                        stopSelf();
                    }
                });
            }
        }
        void shutdown() {
            if (!closed.compareAndSet(false, true))
                return;
            try {
                socket.shutdownInput();
            } catch (Exception ignored) {
            }
            try {
                socket.shutdownOutput();
            } catch (Exception ignored) {
            }
            try {
                socket.close();
            } catch (Exception ignored) {
            }
            synchronized (this) {
                if (vpn != null)
                    try {
                        vpn.close();
                    } catch (IOException ignored) {
                    }
            }
        }
    }
}
