package local.usb.maclink;

import android.content.*;
import android.net.VpnService;

/** Only shell/system senders with DUMP may announce a new, ephemeral USB attachment. */
public final class Cable extends BroadcastReceiver {
    static final String SOCKET = "maclink_v1";
    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("usb", Context.MODE_PRIVATE);
    }
    static boolean attach(Context c, Intent i) {
        String ticket = i.getStringExtra("ticket");
        if (ticket == null || !ticket.matches("[0-9a-f]{64}"))
            return false;
        SharedPreferences p = prefs(c);
        boolean changed = !ticket.equals(p.getString("ticket", ""));
        p.edit().putString("ticket", ticket).apply();
        if (changed && !Link.up)
            Link.error = "";
        if (!p.getBoolean("armed", false) || !p.getBoolean("auto", true) || VpnService.prepare(c) != null)
            return true;
        if (!changed && Link.up)
            return true;
        try {
            start(c);
            return true;
        } catch (RuntimeException restricted) {
            return false;
        }
    }
    static void start(Context c) {
        c.startForegroundService(new Intent(c, Link.class).setAction("start"));
    }
    @Override
    public void onReceive(Context c, Intent i) {
        setResultCode(attach(c, i) ? 1 : 2);
    }
}
