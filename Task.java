package com.godsownroads.bussim;

/** A background job of the network layer. */
final class Task implements Runnable {
  private final Net net;
  private final int kind, session;
  private final Peer peer;

  Task(Net net, int kind, int session, Peer peer) { this.net = net; this.kind = kind; this.session = session; this.peer = peer; }

  public void run() {
    if (kind == 1) net.accept(session);
    else if (kind == 2) net.answer(session);
    else if (kind == 3) net.search(session);
    else if (kind == 4) net.connect(session, peer);
    else if (kind == 5) net.read(session, peer);
    else if (kind == 6) net.write(peer);
    else net.tick(session);
  }
}
