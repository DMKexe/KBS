import java.io.*;
import java.nio.file.*;

/** One "phone" of the LAN tests: reads commands from stdin and drives the network layer, either the compiled
 *  Java classes (mode jvm) or the exact classes.dex that goes into the APK (mode dex). */
public class Phone {
  public static void main(String[] argv) throws Throwable {
    boolean dex = argv[0].equals("dex");
    DexRun vm = dex ? new DexRun(Files.readAllBytes(Path.of(argv[1]))) : null;
    final String cls = "Lcom/godsownroads/bussim/Net;";
    Object net = dex ? vm.construct(cls, "(Landroid/content/Context;)V", new DexRun.Prim(0))
                     : Class.forName("com.godsownroads.bussim.Net").getConstructor(Class.forName("android.content.Context")).newInstance(new Object[]{null});
    PrintStream out = new PrintStream(new FileOutputStream(FileDescriptor.out), true, "UTF-8");
    Call call = (name, sig, args) -> {
      if (dex) {
        Object[] words = new Object[args.length + 1]; words[0] = net;
        for (int i = 0; i < args.length; i++) words[i + 1] = args[i] instanceof Integer n ? new DexRun.Prim(n) : args[i] instanceof Boolean f ? new DexRun.Prim(f ? 1 : 0) : args[i];
        return vm.call(vm.find(cls, name, sig), words);
      }
      for (var m : net.getClass().getMethods()) if (m.getName().equals(name)) return m.invoke(net, args);
      throw new IllegalStateException(name);
    };
    Thread pump = new Thread(() -> {
      try {
        while (true) {
          String ev = (String) call.run("poll", "()Ljava/lang/String;");
          if (!ev.isEmpty()) for (String line : ev.split("\n")) synchronized (out) { out.println("E " + line); }
          Thread.sleep(15);
        }
      } catch (Throwable t) { t.printStackTrace(); System.exit(2); }
    });
    pump.setDaemon(true); pump.start();
    BufferedReader in = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
    String line;
    while ((line = in.readLine()) != null) {
      String[] a = line.split("\t", -1); String id = a[0], op = a[1];
      Object res = switch (op) {
        case "host", "announce" -> call.run(op, op.equals("host") ? "(Ljava/lang/String;)Ljava/lang/String;" : "(Ljava/lang/String;)V", a[2]);
        case "join" -> call.run(op, "(Ljava/lang/String;I)V", a[2], Integer.parseInt(a[3]));
        case "send" -> call.run(op, "(Ljava/lang/String;)V", a[2]);
        case "sendTo" -> call.run(op, "(ILjava/lang/String;)V", Integer.parseInt(a[2]), a[3]);
        case "drop" -> call.run(op, "(I)V", Integer.parseInt(a[2]));
        case "scan" -> call.run(op, "(Z)V", a[2].equals("true"));
        case "stop" -> call.run(op, "()V");
        case "addresses" -> call.run(op, "()Ljava/lang/String;");
        default -> "unknown";
      };
      synchronized (out) { out.println("R " + id + " " + (res == null ? "" : res)); }
    }
    System.exit(0);
  }
  interface Call { Object run(String name, String sig, Object... args) throws Throwable; }
}
