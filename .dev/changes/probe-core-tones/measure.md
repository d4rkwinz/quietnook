# Render CPU before and after the tone tables

Engineering evidence only: a desktop JVM on a Mac. These figures do not count for QN-01, QN-02 or any M0 threshold, and they say nothing about a phone.

## Program

`Measure.java` renders five buses, all slots at level 100, bed on, rooms alternating, in 480-frame blocks. It renders 10 s of audio as warm-up and then 60 s of audio, reads the thread CPU time with `ThreadMXBean` around the 60 s, and prints it as a percentage of one core. It calls `Bus` directly, so the mixer envelope, chirp and mute gate are not in the figure; the tones, the bed and the slot gains are.

```java
import java.lang.management.ManagementFactory;
import java.lang.management.ThreadMXBean;
import quietnook.probe.core.ProbeProfile;
import quietnook.probe.core.RoomId;
import quietnook.probe.core.mix.Bus;

/** Thread CPU of five buses (all slots at 100, bed on) rendering 60 s of audio after 10 s of warm-up. */
public class Measure {
    public static void main(String[] args) {
        ProbeProfile profile = new ProbeProfile();
        int[] levels = {100, 100, 100, 100, 100};
        Bus[] buses = new Bus[5];
        for (int b = 0; b < buses.length; b++) {
            buses[b] = new Bus(profile);
            buses[b].start(b % 2 == 0 ? RoomId.PORCH_STANDIN : RoomId.CAFE_STANDIN, levels);
        }
        float[] out = new float[profile.getBlockFrames()];
        int blocksPerSecond = profile.getSampleRate() / profile.getBlockFrames();
        double sink = render(buses, out, 10 * blocksPerSecond);
        ThreadMXBean bean = ManagementFactory.getThreadMXBean();
        int seconds = 60;
        long t0 = bean.getCurrentThreadCpuTime();
        sink += render(buses, out, seconds * blocksPerSecond);
        long cpu = bean.getCurrentThreadCpuTime() - t0;
        System.out.printf("five buses: %.2f %% of one core (%d ms CPU for %d s of audio, checksum %.3f)%n",
            100.0 * cpu / (seconds * 1e9), cpu / 1_000_000, seconds, sink);
    }

    private static double render(Bus[] buses, float[] out, int blocks) {
        double sum = 0;
        for (int k = 0; k < blocks; k++) {
            for (Bus bus : buses) {
                bus.render(out, 0, out.length);
                sum += out[k % out.length];
            }
        }
        return sum;
    }
}
```

## How to run it

Compile `probe/core` main at each commit (for example with `cd probe && ./gradlew :core:compileKotlin`, which writes `probe/core/build/classes/kotlin/main`), copy that folder aside for each commit, then run, one JVM at a time and alternating the two commits:

```sh
java -cp <classes of the commit>:<kotlin-stdlib-2.2.10.jar> Measure.java
```

`<kotlin-stdlib-2.2.10.jar>` is the jar of `org.jetbrains.kotlin:kotlin-stdlib:2.2.10` from the Gradle cache. The JVM runs with default flags (tiered compilation, C2), unlike the C1-only test JVM.

## Machine

Apple M2, 8 cores, macOS, Zulu JDK 17.0.21.

## Figures

Taken on 2026-12-30 in one session, alternating before (main 5841e04) and after (the tone tables), one JVM at a time, six runs each. The load average beside each run is the 1-minute figure read just before it. The machine was not quiet: the load average stayed between 47 and 58 (8 cores), with other apps using about 2.6 cores at the time, so the absolute figures carry that noise.

| Run | Before: % of one core (load) | After: % of one core (load) |
|-----|------------------------------|-----------------------------|
| 1 | 5.33 (54.3) | 0.65 (49.4) |
| 2 | 5.16 (49.4) | 0.64 (47.9) |
| 3 | 5.22 (47.9) | 0.64 (50.6) |
| 4 | 5.28 (50.4) | 0.77 (55.1) |
| 5 | 5.25 (55.1) | 0.64 (57.9) |
| 6 | 5.27 (58.1) | 0.67 (54.1) |

- Before: median 5.26 %, spread 5.16 to 5.33 %.
- After: median 0.65 %, spread 0.64 to 0.77 %.
- Every run printed the same checksum (12.122), so both builds rendered the same samples in this span.

What these figures leave out:
- The program calls `Bus` directly: the mixer envelope, the chirp and the mute gate are not in the figure.
- They come from this program only, so they are not compared with the proposed 5 % limit or with the lead's 5.39 %, which another program measured.
- Memory: the tables add about 940 KiB per mixer; with five buses 25 of them (about 470 KiB) are read. The 16 MB L2 cache of this Mac holds them all, so these figures cannot show cache misses on a phone.
- Nothing here says anything about a phone.
