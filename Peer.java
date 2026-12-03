package com.godsownroads.bussim;

import java.net.Socket;
import java.util.concurrent.LinkedBlockingQueue;

/** One connection: the host has one per player, a player has one to the host. */
final class Peer {
  final int id;
  final LinkedBlockingQueue<String> out = new LinkedBlockingQueue<String>();
  volatile Socket socket;
  volatile boolean writing;
  String address;
  int port;

  Peer(int id) { this.id = id; }

  void offer(String line) {
    int waiting = out.size();
    if (waiting > 40 && line.startsWith("*")) return;     // slow link: skip old positions
    if (waiting > 400) { close(); return; }
    out.offer(line);
  }

  /** Sends what is queued, then closes. An empty line is the stop marker. */
  void end() {
    out.offer("");
    if (!writing) close();
  }

  void close() {
    Socket s = socket;
    if (s == null) return;
    try { s.close(); } catch (Exception ignored) { }
  }
}
