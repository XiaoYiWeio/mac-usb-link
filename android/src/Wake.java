package local.usb.maclink;
import android.app.Activity;
import android.os.Bundle;
public final class Wake extends Activity {
    @Override
    public void onCreate(Bundle b) {
        super.onCreate(b);
        try {
            Cable.attach(this, getIntent());
        } finally {
            finish();
        }
    }
}
