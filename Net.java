package com.godsownroads.bussim;

import android.content.Context;
import android.net.wifi.WifiManager;
import android.webkit.JavascriptInterface;
import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.util.Enumeration;
import java.util.Iterator;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.LinkedBlockingQueue;

/**
 * LAN transport used by the game through the KBSNet bridge. It only moves lines of text; the rules live
 * in net.js. TCP carries the game, UDP "KBS1?" questions find servers on the same Wi-Fi or hotspot.
 *
 * Events read with poll():  O id | C | M id line | S id line | X id why | F ip port|info | E text
 * Lines starting with '*' are positions: the host passes them straight on to the other players.
 */
public final class Net {
  static final int GAME_PORT = 47568, FIND_PORT = 47569, LIMIT = 12;
  private final Context context;
  private final LinkedBlockingQueue<String> events = new LinkedBlockingQueue<String>();
  private final ConcurrentHashMap<Integer, Peer> peers = new ConcurrentHashMap<Integer, Peer>();
  private volatile int session, searching;
  private volatile ServerSocket server;
  private volatile DatagramSocket responder, finder;
  private volatile String info = "";
  private volatile int port;
  private int lastId;
  private WifiManager.MulticastLock lock;

  public Net(Context context) { this.context = context; }

  /* ---------- called by the game ---------- */

  @JavascriptInterface public String host(String about) {
    stop();
    ServerSocket open = null;
    for (int p = GAME_PORT; p < GAME_PORT + 12 && open == null; p += 2) {
      ServerSocket s = null;
      try {
        s = new ServerSocket();
        s.setReuseAddress(true);
        s.bind(new InetSocketAddress(p));
        open = s;
        port = p;
      } catch (Exception busy) { shut(s); }
    }
    if (open == null) return "err:No free network port";
    server = open;
    info = about;
    lastId = 0;
    radio(true);
    int now = session;
    start(1, now, null);
    start(2, now, null);
    start(7, now, null);
    return "ok:" + port;
  }

  @JavascriptInterface public void announce(String about) { info = about; }

  @JavascriptInterface public void join(String address, int at) {
    stop();
    Peer p = new Peer(0);
    p.address = address;
    p.port = at;
    peers.put(0, p);
    int now = session;
    start(4, now, p);
    start(7, now, null);
  }

  @JavascriptInterface public void send(String line) {
    if (line.length() == 0) return;
    Iterator<Peer> it = peers.values().iterator();
    while (it.hasNext()) it.next().offer(line);
  }

  @JavascriptInterface public void sendTo(int id, String line) {
    Peer p = peers.get(id);
    if (p != null && line.length() > 0) p.offer(line);
  }

  @JavascriptInterface public void drop(int id) {
    Peer p = peers.get(id);
    if (p != null) p.end();
  }

  @JavascriptInterface public String poll() {
    StringBuilder b = new StringBuilder();
    for (int i = 0; i < 400; i++) {
      String e = events.poll();
      if (e == null) break;
      b.append(e).append('\n');
    }
    return b.toString();
  }

  @JavascriptInterface public void scan(boolean on) {
    searching++;
    shut(finder);
    finder = null;
    if (on) { radio(true); start(3, searching, null); }
  }

  @JavascriptInterface public void stop() {
    session++;
    shut(server);
    server = null;
    shut(responder);
    responder = null;
    Iterator<Peer> it = peers.values().iterator();
    while (it.hasNext()) it.next().end();
    peers.clear();
    events.clear();
    radio(false);
  }

  /** This phone's IPv4 addresses, Wi-Fi and hotspot first, separated by spaces. */
  @JavascriptInterface public String addresses() {
    StringBuilder wifi = new StringBuilder(), other = new StringBuilder();
    try {
      Enumeration<NetworkInterface> all = NetworkInterface.getNetworkInterfaces();
      while (all.hasMoreElements()) {
        NetworkInterface card = all.nextElement();
        if (!card.isUp() || card.isLoopback()) continue;
        String n = card.getName();
        if (n.startsWith("rmnet") || n.startsWith("ccmni") || n.startsWith("tun") || n.startsWith("dummy")) continue;
        StringBuilder to = n.startsWith("wlan") || n.startsWith("ap") || n.startsWith("swlan") || n.startsWith("softap") ? wifi : other;
        Enumeration<InetAddress> list = card.getInetAddresses();
        while (list.hasMoreElements()) {
          InetAddress a = list.nextElement();
          if (a.getAddress().length == 4) to.append(a.getHostAddress()).append(' ');
        }
      }
    } catch (Exception ignored) { }
    return wifi.append(other.toString()).toString().trim();
  }

  /* ---------- background jobs ---------- */

  private void start(int kind, int now, Peer p) {
    Thread t = new Thread(new Task(this, kind, now, p));
    t.setDaemon(true);
    t.start();
  }

  private void emit(int now, String event) { if (now == session) events.offer(event); }

  void accept(int now) {
    ServerSocket s = server;
    while (now == session && s != null) {
      try {
        Socket c = s.accept();
        if (now != session || peers.size() >= LIMIT) { c.close(); continue; }
        c.setTcpNoDelay(true);
        Peer p = new Peer(++lastId);
        p.socket = c;
        p.writing = true;
        peers.put(p.id, p);
        emit(now, "O " + p.id);
        start(6, now, p);
        start(5, now, p);
      } catch (Exception e) {
        if (now == session) { emit(now, "E Server stopped: " + e.getMessage()); return; }
      }
    }
  }

  void connect(int now, Peer p) {
    try {
      Socket c = new Socket();
      p.socket = c;
      c.connect(new InetSocketAddress(p.address, p.port), 6000);
      if (now != session) { p.close(); return; }
      c.setTcpNoDelay(true);
      p.writing = true;
      emit(now, "C");
      start(6, now, p);
    } catch (Exception e) {
      p.close();
      if (peers.remove(p.id, p)) emit(now, "X 0 unreachable");
      return;
    }
    read(now, p);
  }

  void read(int now, Peer p) {
    String why = pump(now, p);
    if (peers.remove(p.id, p)) emit(now, "X " + p.id + " " + why);
    p.writing = false;
    p.end();
  }

  /** Reads lines until the connection ends and says why it did. */
  private String pump(int now, Peer p) {
    try {
      p.socket.setSoTimeout(15000);
      InputStream in = new BufferedInputStream(p.socket.getInputStream());
      byte[] line = new byte[4096];
      int n = 0;
      while (now == session) {
        int ch = in.read();
        if (ch < 0) break;
        if (ch == '\n') {
          if (n > 0) take(now, p, new String(line, 0, n, "UTF-8"));
          n = 0;
        } else if (n < line.length) line[n++] = (byte) ch;
        else return "bad data";
      }
    } catch (SocketTimeoutException silent) { return "timeout"; }
    catch (Exception e) { return "lost"; }
    return "closed";
  }

  private void take(int now, Peer p, String line) {
    if (line.equals(".")) return;                       // keep-alive
    if (!line.startsWith("*")) { emit(now, "M " + p.id + " " + line); return; }
    String body = line.substring(1);
    if (server != null) {                               // host: pass the position to everyone else
      String relay = "*" + p.id + " " + body;
      Iterator<Peer> it = peers.values().iterator();
      while (it.hasNext()) { Peer o = it.next(); if (o != p) o.offer(relay); }
    }
    if (events.size() < 300) emit(now, "S " + p.id + " " + body);
  }

  void write(Peer p) {
    try {
      OutputStream out = new BufferedOutputStream(p.socket.getOutputStream());
      while (true) {
        String line = p.out.take();
        if (line.length() == 0) break;
        out.write(line.getBytes("UTF-8"));
        out.write('\n');
        if (p.out.isEmpty()) out.flush();
      }
      out.flush();
    } catch (Exception ignored) { }
    p.close();
  }

  void tick(int now) {
    while (now == session) {
      try { Thread.sleep(2500L); } catch (Exception e) { return; }
      if (now == session) send(".");
    }
  }

  /** Host side of discovery: answer every "KBS1?" with the server's port and description. */
  void answer(int now) {
    try {
      DatagramSocket d = new DatagramSocket((java.net.SocketAddress) null);
      d.setReuseAddress(true);
      d.bind(new InetSocketAddress(FIND_PORT));
      responder = d;
      byte[] in = new byte[64];
      while (now == session) {
        DatagramPacket q = new DatagramPacket(in, in.length);
        d.receive(q);
        if (!new String(in, 0, q.getLength(), "UTF-8").startsWith("KBS1?")) continue;
        byte[] out = ("KBS1!|" + port + "|" + info).getBytes("UTF-8");
        d.send(new DatagramPacket(out, out.length, q.getAddress(), q.getPort()));
      }
      d.close();
    } catch (Exception e) { emit(now, "E Players cannot find this server automatically; use the address"); }
  }

  /** Player side of discovery: ask the whole network about once a second. */
  void search(int now) {
    DatagramSocket d = null;
    try {
      d = new DatagramSocket();
      finder = d;
      d.setBroadcast(true);
      d.setSoTimeout(900);
      byte[] ask = "KBS1?".getBytes("UTF-8");
      byte[] in = new byte[1200];
      while (now == searching) {
        shout(d, ask, "255.255.255.255");
        shout(d, ask, "127.0.0.1");
        shoutLocal(d, ask);
        try {
          while (now == searching) {
            DatagramPacket r = new DatagramPacket(in, in.length);
            d.receive(r);
            String s = new String(in, 0, r.getLength(), "UTF-8");
            if (s.startsWith("KBS1!|") && now == searching && events.size() < 300)
              events.offer("F " + r.getAddress().getHostAddress() + " " + s.substring(6));
          }
        } catch (SocketTimeoutException quiet) { }
      }
    } catch (Exception e) { if (now == searching) events.offer("E Cannot search this network"); }
    shut(d);
  }

  private void shout(DatagramSocket d, byte[] ask, String to) {
    try { d.send(new DatagramPacket(ask, ask.length, InetAddress.getByName(to), FIND_PORT)); } catch (Exception ignored) { }
  }

  /** Also ask each interface's own broadcast address, which is what reaches a hotspot's players. */
  private void shoutLocal(DatagramSocket d, byte[] ask) {
    try {
      Enumeration<NetworkInterface> all = NetworkInterface.getNetworkInterfaces();
      while (all.hasMoreElements()) {
        Iterator<InterfaceAddress> it = all.nextElement().getInterfaceAddresses().iterator();
        while (it.hasNext()) {
          InetAddress b = it.next().getBroadcast();
          if (b != null) try { d.send(new DatagramPacket(ask, ask.length, b, FIND_PORT)); } catch (Exception ignored) { }
        }
      }
    } catch (Exception ignored) { }
  }

  /* ---------- helpers ---------- */

  private static void shut(ServerSocket s) { if (s != null) try { s.close(); } catch (Exception ignored) { } }
  private static void shut(DatagramSocket s) { if (s != null) try { s.close(); } catch (Exception ignored) { } }

  /** Some phones drop broadcast packets unless an app holds this lock. */
  private void radio(boolean on) {
    if (context == null) return;
    try {
      if (lock == null) {
        lock = ((WifiManager) context.getSystemService("wifi")).createMulticastLock("kbs");
        lock.setReferenceCounted(false);
      }
      if (on) lock.acquire(); else lock.release();
    } catch (Exception ignored) { }
  }
}
