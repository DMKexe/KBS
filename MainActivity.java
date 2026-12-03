package com.godsownroads.bussim;

import android.app.Activity;
import android.os.Bundle;
import android.webkit.WebSettings;
import android.webkit.WebView;

public class MainActivity extends Activity {
  private WebView web;
  private Net net;

  protected void onCreate(Bundle state) {
    super.onCreate(state);
    getWindow().addFlags(128);                 // keep the screen on
    web = new WebView(this);
    WebSettings s = web.getSettings();
    s.setJavaScriptEnabled(true);
    s.setDomStorageEnabled(true);
    s.setMediaPlaybackRequiresUserGesture(false);
    s.setTextZoom(100);
    net = new Net(getApplicationContext());
    web.addJavascriptInterface(net, "KBSNet");
    web.loadUrl("file:///android_asset/index.html");
    setContentView(web);
  }

  protected void onPause() { super.onPause(); js("window.onAppPause&&onAppPause()"); web.onPause(); }
  protected void onResume() { super.onResume(); web.onResume(); js("window.onAppResume&&onAppResume()"); }
  protected void onDestroy() { net.stop(); super.onDestroy(); }

  public void onBackPressed() {
    if ("MENU".equals(web.getTitle())) super.onBackPressed();
    else js("window.onAndroidBack&&onAndroidBack()");
  }

  public void onWindowFocusChanged(boolean focus) {
    super.onWindowFocusChanged(focus);
    if (focus) getWindow().getDecorView().setSystemUiVisibility(0x1706);
  }

  private void js(String code) { web.evaluateJavascript(code, null); }
}
