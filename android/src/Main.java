package local.usb.maclink;

import android.app.*;
import android.content.*;
import android.content.res.ColorStateList;
import android.graphics.*;
import android.graphics.drawable.*;
import android.net.*;
import android.os.*;
import android.view.*;
import android.widget.*;
import java.net.URL;
import java.util.Locale;
import javax.net.ssl.HttpsURLConnection;

public final class Main extends Activity {
    private static final int BG = 0xfff2f5fb, INK = 0xff152b4b, MUTED = 0xff576981, BLUE = 0xff215acc,
                             WHITE = 0xffffffff, SOFT = 0xffe4edff, GREEN = 0xff037262;
    private final Handler h = new Handler(Looper.getMainLooper());
    private final Runnable tick = this::render;
    private TextView status, detail, down, up, timing, testInfo;
    private Button connect, test;
    private Diagram diagram;
    private long last;
    private boolean checking;
    private String result = "";
    int dp(int n) {
        return Math.round(n * getResources().getDisplayMetrics().density);
    }
    LinearLayout box(boolean horizontal) {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(horizontal ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
        if (horizontal)
            l.setGravity(Gravity.CENTER_VERTICAL);
        return l;
    }
    GradientDrawable bg(int color, int radius) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(radius));
        return g;
    }
    void pad(View v, int x, int y) {
        v.setPadding(dp(x), dp(y), dp(x), dp(y));
    }
    void put(LinearLayout l, View v, int margin, boolean flex) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(flex ? 0 : -1, -2, flex ? 1 : 0);
        p.topMargin = dp(margin);
        l.addView(v, p);
    }
    TextView text(String s, int size, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(color);
        if (bold)
            t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setLineSpacing(dp(2), 1);
        t.setIncludeFontPadding(false);
        return t;
    }
    Button button(String s, int c, int fill) {
        Button b = new Button(this);
        b.setAllCaps(false);
        b.setText(s);
        b.setTextSize(16);
        b.setTextColor(c);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setMinimumHeight(dp(51));
        b.setBackground(new RippleDrawable(ColorStateList.valueOf(0x206e90ce), bg(fill, 16), null));
        return b;
    }
    LinearLayout card(LinearLayout l) {
        LinearLayout c = box(false);
        pad(c, 18, 17);
        c.setBackground(bg(WHITE, 20));
        put(l, c, 14, false);
        return c;
    }
    TextView metric(LinearLayout l, String label) {
        LinearLayout item = box(false);
        put(l, item, 0, true);
        put(item, text(label, 12, 0xffc7d9ff, false), 0, false);
        TextView num = text("—", 15, WHITE, true);
        put(item, num, 5, false);
        return num;
    }
    @Override
    public void onCreate(Bundle saved) {
        super.onCreate(saved);
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(BG);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            scroll.setOnApplyWindowInsetsListener((v, i) -> {
                Insets p = i.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                v.setPadding(p.left, p.top, p.right, p.bottom);
                return i;
            });
        }
        setContentView(scroll);
        LinearLayout root = box(false);
        pad(root, 20, 18);
        scroll.addView(root);
        LinearLayout header = box(true);
        put(root, header, 0, false);
        put(header, text("Mac 上网", 26, INK, true), 0, true);
        TextView help = text("使用说明", 14, BLUE, true);
        pad(help, 6, 10);
        help.setOnClickListener(v -> instructions());
        header.addView(help);
        LinearLayout hero = box(false);
        pad(hero, 20, 20);
        put(root, hero, 16, false);
        GradientDrawable grad =
            new GradientDrawable(GradientDrawable.Orientation.TL_BR, new int[] {0xff102d62, 0xff2052b2});
        grad.setCornerRadius(dp(24));
        hero.setBackground(grad);
        diagram = new Diagram();
        hero.addView(diagram, new LinearLayout.LayoutParams(-1, dp(93)));
        status = text("", 23, WHITE, true);
        status.setGravity(Gravity.CENTER);
        put(hero, status, 8, false);
        detail = text("", 13, 0xffdce8ff, false);
        detail.setGravity(Gravity.CENTER);
        put(hero, detail, 6, false);
        View bar = new View(this);
        bar.setBackgroundColor(0x32ffffff);
        put(hero, bar, 20, false);
        bar.getLayoutParams().height = dp(1);
        LinearLayout numbers = box(true);
        put(hero, numbers, 15, false);
        down = metric(numbers, "接收");
        up = metric(numbers, "发送");
        timing = metric(numbers, "连接时长");
        connect = button("连接 Mac", WHITE, BLUE);
        put(root, connect, 16, false);
        connect.setOnClickListener(v -> {
            if (Link.up || Link.opening) {
                startService(new Intent(this, Link.class).setAction("stop"));
                Link.error = "已断开，可手动重新连接";
                h.postDelayed(tick, 250);
                return;
            }
            Intent ask = VpnService.prepare(this);
            if (ask != null)
                startActivityForResult(ask, 70);
            else
                start();
        });
        LinearLayout auto = card(root);
        LinearLayout row = box(true);
        put(auto, row, 0, false);
        put(row, text("插线自动连接", 16, INK, true), 0, true);
        Switch sw = new Switch(this);
        sw.setChecked(Cable.prefs(this).getBoolean("auto", true));
        sw.setContentDescription("插线自动连接");
        sw.setOnCheckedChangeListener((v, yes) -> Cable.prefs(this).edit().putBoolean("auto", yes).apply());
        row.addView(sw);
        put(auto,
            text("首次连接需允许 VPN。再次接入已配对的 Mac 后会自动连接，拔线自动断开。", 13, MUTED, false),
            9, false);
        LinearLayout check = card(root);
        put(check, text("网络检测", 16, INK, true), 0, false);
        testInfo = text("", 13, MUTED, false);
        put(check, testInfo, 8, false);
        test = button("测试网络", BLUE, SOFT);
        put(check, test, 12, false);
        test.setOnClickListener(v -> probe());
        put(root, text("使用本机 VPN 通道，与其他 VPN 不能同时开启。", 12, MUTED, false), 17, false);
    }
    private void instructions() {
        new AlertDialog.Builder(this)
            .setTitle("用 Mac 的网络上网")
            .setMessage("1. Mac 保持联网并登录桌面。用数据线连接这台手机，开启 USB 调试并信任这台 Mac。\n\n"
                + "2. 首次点「连接 Mac」，由你确认系统 VPN 请求。其他 VPN 会与本应用冲突。\n\n"
                + "3. 点「测试网络」检查连接。若未连上，请等几秒，确认 Mac 助手在运行，再重新插线。\n\n"
                + "4. 关闭自动连接只影响下次插线。可随时点「断开」恢复手机原网络。\n\n"
                + "本机借助 USB 转发 IPv4 TCP 和 UDP。请只在获准共享的网络上使用。部分应用仍要求 Wi-Fi "
                  + "或移动网络，Mac 上的浏览器代理设置不会自动同步。")
            .setPositiveButton("知道了", null)
            .show();
    }
    @Override
    protected void onActivityResult(int request, int resultCode, Intent data) {
        super.onActivityResult(request, resultCode, data);
        if (request == 70) {
            if (resultCode == RESULT_OK)
                start();
            else
                Link.error = "未允许 VPN，可以重新连接";
        }
    }
    private void start() {
        Cable.prefs(this).edit().putBoolean("armed", true).apply();
        try {
            Cable.start(this);
        } catch (RuntimeException e) {
            Link.error = "无法启动，请重试";
        }
        h.postDelayed(tick, 250);
    }
    @Override
    protected void onResume() {
        super.onResume();
        render();
    }
    @Override
    protected void onPause() {
        h.removeCallbacks(tick);
        super.onPause();
    }
    private String bytes(long b) {
        if (b >= 1048576)
            return String.format(Locale.US, "%.1f MB", b / 1048576.0);
        return (b / 1024) + " KB";
    }
    private void render() {
        h.removeCallbacks(tick);
        boolean live = Link.up;
        if (last != Link.since) {
            last = Link.since;
            checking = false;
            result = "";
        }
        if (live != diagram.live) {
            diagram.live = live;
            diagram.invalidate();
        }
        status.setText(live ? "已连接 Mac" : Link.opening ? "正在连接" : "尚未连接");
        detail.setText(live            ? "手机流量正通过 USB 转发"
                : Link.opening         ? "正在确认 Mac 连接"
                : Link.error.isEmpty() ? "插入数据线，开启 USB 调试"
                                       : Link.error);
        down.setText(live ? bytes(Link.received) : "—");
        up.setText(live ? bytes(Link.sent) : "—");
        long secs = Math.max(0, (SystemClock.elapsedRealtime() - Link.since) / 1000);
        timing.setText(live ? String.format(Locale.US, "%02d:%02d", secs / 60, secs % 60) : "—");
        connect.setText(live ? "断开" : Link.opening ? "取消连接" : "连接 Mac");
        test.setEnabled(live && !checking);
        test.setAlpha(test.isEnabled() ? 1f : .5f);
        testInfo.setText(!live     ? "连接后点测试，将访问小米网络检测服务。"
                : checking         ? "正在检查 HTTPS 连接…"
                : result.isEmpty() ? "点下方按钮，通过 USB 访问小米网络检测服务。"
                                   : result);
        testInfo.setTextColor(live && result.startsWith("网络正常") && !checking ? GREEN : MUTED);
        h.postDelayed(tick, 800);
    }
    private void probe() {
        final long session = Link.since;
        checking = true;
        result = "";
        render();
        new Thread(() -> {
            boolean ok = false;
            try {
                ConnectivityManager cm = getSystemService(ConnectivityManager.class);
                Network network = cm.getActiveNetwork();
                NetworkCapabilities caps = network == null ? null : cm.getNetworkCapabilities(network);
                if (caps != null && caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) {
                    HttpsURLConnection c = (HttpsURLConnection) network.openConnection(
                        new URL("https://connect.rom.miui.com/generate_204"));
                    try {
                        c.setUseCaches(false);
                        c.setConnectTimeout(6000);
                        c.setReadTimeout(6000);
                        c.setInstanceFollowRedirects(false);
                        ok = c.getResponseCode() == 204;
                    } finally {
                        c.disconnect();
                    }
                }
            } catch (Exception ignored) {
            }
            final String msg =
                ok ? "网络正常 · 已通过 USB 访问小米检测服务" : "未通过检测，请检查 Mac 网络或重新连接";
            h.post(() -> {
                if (Link.since == session) {
                    checking = false;
                    result = msg;
                }
            });
        }, "network-check").start();
    }
    final class Diagram extends View {
        boolean live;
        Diagram() {
            super(Main.this);
        }
        @Override
        protected void onDraw(Canvas c) {
            float ratio = Math.min(getWidth() / 298f, getHeight() / 90f);
            c.translate(getWidth() / 2f - 149 * ratio, getHeight() / 2f - 45 * ratio);
            c.scale(ratio, ratio);
            Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeWidth(3);
            p.setStrokeCap(Paint.Cap.ROUND);
            p.setColor(0xffdceaff);
            c.drawRoundRect(23, 18, 100, 67, 6, 6, p);
            c.drawLine(14, 74, 109, 74, p);
            c.drawLine(57, 62, 66, 62, p);
            c.drawRoundRect(230, 8, 270, 81, 7, 7, p);
            c.drawLine(245, 15, 255, 15, p);
            c.drawLine(246, 74, 254, 74, p);
            p.setColor(live ? 0xff8aefcb : 0xff99baef);
            p.setStrokeWidth(2.5f);
            for (int k = 114; k < 220; k += 10) c.drawLine(k, 44, k + 4, 44, p);
            p.setStyle(Paint.Style.FILL);
            c.drawCircle(167, 44, 17, p);
            p.setStyle(Paint.Style.STROKE);
            p.setColor(0xff123978);
            p.setStrokeWidth(3);
            if (live) {
                c.drawLine(159, 44, 165, 50, p);
                c.drawLine(165, 50, 175, 38, p);
            } else {
                c.drawLine(160, 44, 174, 44, p);
                c.drawLine(169, 39, 174, 44, p);
                c.drawLine(169, 49, 174, 44, p);
            }
        }
    }
}
