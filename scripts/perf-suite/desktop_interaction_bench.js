// Controlled desktop high-rate interaction & background-load stress benchmark (JXA / osascript).
//
// Extends scripts/nm-perf/window_drag_bench.js with:
//   1. Behind-window blur NSVisualEffectView drag (default 180 steps @ ~120 Hz cadence)
//   2. Mission Control 5-round toggle (/System/Applications/Mission Control.app)
//   3. Finder zoom & green-button fullscreen toggle (AppKit zoom/fullscreen + Finder bounds zoom)
//   4. Smooth bounds resize animation (exercises <32K px MTLHeap RT / WindowServer blur resize path)
//   5. Optional background N-thread CPU load overlay (e.g. 4 workers simulating build / Steam Helper)
//      with hard wall-clock self-termination AND unconditional finally cleanup.
//
// Usage:
//   osascript -l JavaScript desktop_interaction_bench.js [options]
//     --mode all|drag|mission-control|zoom|resize   (default: all)
//     --steps N                                     (default: 180)
//     --mc-rounds N                                 (default: 5)
//     --zoom-rounds N                               (default: 3)
//     --resize-steps N                              (default: 120)
//     --cpu-load-threads N                          (default: 0; use 4 for loaded desktop stress)
//     --cpu-load-max-sec N                          (default: 120; hard safety ceiling for burners)
//     --skip-finder                                 (skip opening temporary Finder window)
//     --json                                        (emit structured JSON report)
//     --help                                        (print usage and exit without touching GUI)
//
// Runs Apple-signed via /usr/bin/osascript -l JavaScript (zero AMFI issues on tablet).
ObjC.import('Cocoa');
ObjC.import('Foundation');

function usageText() {
  return [
    'Usage: osascript -l JavaScript desktop_interaction_bench.js [options]',
    '  --mode all|drag|mission-control|zoom|resize  Phase selector (default: all)',
    '  --steps N                                    Drag steps (default: 180)',
    '  --mc-rounds N                                Mission Control toggle rounds (default: 5)',
    '  --zoom-rounds N                              Zoom / fullscreen toggle rounds (default: 3)',
    '  --resize-steps N                             Smooth bounds resize steps (default: 120)',
    '  --cpu-load-threads N                         Background CPU burner count (default: 0)',
    '  --cpu-load-max-sec N                         Hard timeout for CPU burners (default: 120)',
    '  --skip-finder                                Skip temporary Finder window zoom',
    '  --json                                       Emit JSON summary',
    '  --help                                       Show this usage message',
  ].join('\n');
}

function parseArgs(argv) {
  var cfg = {
    mode: 'all',
    steps: 180,
    mcRounds: 5,
    zoomRounds: 3,
    resizeSteps: 120,
    cpuLoadThreads: 0,
    cpuLoadMaxSec: 120,
    skipFinder: false,
    json: false,
    help: false,
  };
  var validModes = { all: 1, drag: 1, 'mission-control': 1, zoom: 1, resize: 1 };
  for (var i = 0; i < argv.length; ++i) {
    var a = argv[i];
    if (a === '--help' || a === '-h') {
      cfg.help = true;
    } else if (a === '--json') {
      cfg.json = true;
    } else if (a === '--skip-finder') {
      cfg.skipFinder = true;
    } else if (a === '--mode' && i + 1 < argv.length) {
      cfg.mode = argv[++i];
      if (!validModes[cfg.mode]) {
        throw new Error('Unknown --mode: ' + cfg.mode);
      }
    } else if (a === '--steps' && i + 1 < argv.length) {
      cfg.steps = Math.max(1, parseInt(argv[++i], 10) || 180);
    } else if (a === '--mc-rounds' && i + 1 < argv.length) {
      cfg.mcRounds = Math.max(1, parseInt(argv[++i], 10) || 5);
    } else if (a === '--zoom-rounds' && i + 1 < argv.length) {
      cfg.zoomRounds = Math.max(1, parseInt(argv[++i], 10) || 3);
    } else if (a === '--resize-steps' && i + 1 < argv.length) {
      cfg.resizeSteps = Math.max(1, parseInt(argv[++i], 10) || 120);
    } else if (a === '--cpu-load-threads' && i + 1 < argv.length) {
      cfg.cpuLoadThreads = Math.max(0, Math.min(16, parseInt(argv[++i], 10) || 0));
    } else if (a === '--cpu-load-max-sec' && i + 1 < argv.length) {
      cfg.cpuLoadMaxSec = Math.max(5, Math.min(600, parseInt(argv[++i], 10) || 120));
    } else if (/^\d+$/.test(a) && i === 0) {
      // Backward-compatible positional steps argument matching window_drag_bench.js
      cfg.steps = Math.max(1, parseInt(a, 10));
      cfg.mode = 'drag';
    } else {
      throw new Error('Unknown argument: ' + a);
    }
  }
  return cfg;
}

function pump(sec) {
  $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(sec));
}

function nowSec() {
  return $.NSDate.date.timeIntervalSince1970;
}

function launchTask(launchPath, args, wait) {
  var task = $.NSTask.alloc.init;
  task.launchPath = $(launchPath);
  var nsArgs = $.NSMutableArray.array;
  for (var i = 0; i < args.length; ++i) {
    nsArgs.addObject($(args[i]));
  }
  task.arguments = nsArgs;
  task.standardOutput = $.NSFileHandle.fileHandleWithNullDevice;
  task.standardError = $.NSFileHandle.fileHandleWithNullDevice;
  task.launch;
  if (wait) {
    task.waitUntilExit;
  }
  return task;
}

function startCpuBurners(count, maxSec) {
  var tasks = [];
  if (count <= 0) return tasks;
  // Self-terminating pure-CPU loop with hard monotonic deadline so workers can never orphan.
  var pyCode =
    'import time; end=time.monotonic()+' + maxSec + '; x=1\n' +
    'while time.monotonic()<end:\n' +
    '    for _ in range(50000):\n' +
    '        x=(x*1664525+1013904223)&0xffffffff\n';
  for (var i = 0; i < count; ++i) {
    try {
      tasks.push(launchTask('/usr/bin/python3', ['-c', pyCode], false));
    } catch (e) {
      // Fall back to /bin/sh tight loop if python3 is unavailable
      tasks.push(launchTask('/bin/sh', ['-c', 't=$(( $(date +%s) + ' + maxSec + ' )); while [ $(date +%s) -lt $t ]; do :; done'], false));
    }
  }
  pump(0.25);
  return tasks;
}

function stopCpuBurners(tasks) {
  for (var i = 0; i < tasks.length; ++i) {
    try {
      if (tasks[i].isRunning) {
        tasks[i].terminate;
      }
    } catch (e) {}
  }
  pump(0.1);
  for (var j = 0; j < tasks.length; ++j) {
    try {
      if (tasks[j].isRunning) {
        tasks[j].interrupt;
      }
    } catch (e) {}
  }
}

function makeBenchWindow() {
  var W = 900, H = 600;
  var style = 15; // titled | closable | miniaturizable | resizable
  var win = $.NSWindow.alloc.initWithContentRectStyleMaskBackingDefer(
    $.NSMakeRect(200, 300, W, H), style, 2 /* buffered */, false);
  // Enable green-button fullscreen collection behavior (1 << 7 = NSWindowCollectionBehaviorFullScreenPrimary)
  win.setCollectionBehavior(128);
  var ve = $.NSVisualEffectView.alloc.initWithFrame($.NSMakeRect(0, 0, W, H));
  ve.setBlendingMode(0); // behind window
  ve.setState(1);        // active
  ve.setAutoresizingMask(18); // widthSizable (2) | heightSizable (16)
  win.setContentView(ve);
  win.setTitle($('NM desktop interaction bench'));
  win.makeKeyAndOrderFront($());
  return win;
}

function runDrag(win, steps) {
  win.setFrameDisplay($.NSMakeRect(200, 300, 900, 600), true);
  pump(0.3);
  var t0 = nowSec();
  for (var i = 0; i < steps; ++i) {
    var x = 150 + 1400 * Math.abs(Math.sin(i / 30));
    var y = 250 + 500 * Math.abs(Math.cos(i / 45));
    win.setFrameOrigin($.NSMakePoint(x, y));
    pump(1 / 120);
  }
  var elapsed = nowSec() - t0;
  return {
    steps: steps,
    elapsed_s: +elapsed.toFixed(3),
    move_hz: +(steps / Math.max(0.001, elapsed)).toFixed(1),
  };
}

function runResize(win, steps) {
  win.setFrameDisplay($.NSMakeRect(160, 180, 720, 480), true);
  pump(0.3);
  var t0 = nowSec();
  for (var i = 0; i < steps; ++i) {
    var phase = (i / Math.max(1, steps - 1)) * Math.PI * 4.0;
    var w = Math.round(640 + 680 * (0.5 + 0.5 * Math.sin(phase)));
    var h = Math.round(420 + 440 * (0.5 + 0.5 * Math.cos(phase * 0.75)));
    win.setFrameDisplay($.NSMakeRect(140, 140, w, h), true);
    pump(1 / 120);
  }
  var elapsed = nowSec() - t0;
  return {
    steps: steps,
    elapsed_s: +elapsed.toFixed(3),
    resize_hz: +(steps / Math.max(0.001, elapsed)).toFixed(1),
  };
}

function runMissionControl(rounds) {
  var roundMs = [];
  var t0 = nowSec();
  for (var r = 0; r < rounds; ++r) {
    var rt0 = nowSec();
    try {
      // Enter Mission Control
      launchTask('/usr/bin/open', ['-a', 'Mission Control'], true);
      pump(0.65);
      // Exit Mission Control
      launchTask('/usr/bin/open', ['-a', 'Mission Control'], true);
      pump(0.55);
    } catch (e) {
      return { rounds: r, elapsed_s: +(nowSec() - t0).toFixed(3), error: String(e), round_ms: roundMs };
    }
    roundMs.push(+((nowSec() - rt0) * 1000.0).toFixed(1));
  }
  return {
    rounds: rounds,
    elapsed_s: +(nowSec() - t0).toFixed(3),
    round_ms: roundMs,
  };
}

function runZoomAndFullscreen(win, rounds, skipFinder) {
  var t0 = nowSec();
  var zoomToggles = 0;
  var fullscreenToggles = 0;
  var finderZoomed = false;

  // AppKit zoom + native green-button fullscreen on the vibrant benchmark window
  win.setFrameDisplay($.NSMakeRect(200, 220, 860, 560), true);
  pump(0.25);
  for (var r = 0; r < rounds; ++r) {
    win.zoom($());
    pump(0.45);
    win.zoom($());
    pump(0.35);
    zoomToggles += 2;
  }
  try {
    win.toggleFullScreen($());
    pump(0.95);
    win.toggleFullScreen($());
    pump(0.85);
    fullscreenToggles = 2;
  } catch (e) {
    // Some headless sessions may reject fullscreen transition
  }

  // Optional Finder window zoom exercise
  if (!skipFinder) {
    try {
      var finder = Application('Finder');
      var fw = finder.FinderWindow().make();
      fw.bounds = { x: 160, y: 120, width: 780, height: 520 };
      pump(0.35);
      fw.zoomed = true;
      pump(0.45);
      fw.zoomed = false;
      pump(0.35);
      fw.close();
      finderZoomed = true;
    } catch (e) {
      finderZoomed = false;
    }
  }

  return {
    rounds: rounds,
    zoom_toggles: zoomToggles,
    fullscreen_toggles: fullscreenToggles,
    finder_zoomed: finderZoomed,
    elapsed_s: +(nowSec() - t0).toFixed(3),
  };
}

function run(argv) {
  var cfg = parseArgs(argv || []);
  if (cfg.help) {
    return usageText();
  }

  var app = $.NSApplication.sharedApplication;
  app.setActivationPolicy(1); // accessory: no Dock icon
  var burners = [];
  var win = null;
  var phases = {};
  var totalT0 = nowSec();

  try {
    burners = startCpuBurners(cfg.cpuLoadThreads, cfg.cpuLoadMaxSec);
    win = makeBenchWindow();
    app.activateIgnoringOtherApps(true);
    pump(0.5);

    if (cfg.mode === 'all' || cfg.mode === 'drag') {
      phases.drag = runDrag(win, cfg.steps);
    }
    if (cfg.mode === 'all' || cfg.mode === 'resize') {
      phases.resize = runResize(win, cfg.resizeSteps);
    }
    if (cfg.mode === 'all' || cfg.mode === 'zoom') {
      phases.zoom = runZoomAndFullscreen(win, cfg.zoomRounds, cfg.skipFinder);
    }
    if (cfg.mode === 'all' || cfg.mode === 'mission-control') {
      phases.mission_control = runMissionControl(cfg.mcRounds);
    }
  } finally {
    if (win) {
      try {
        win.orderOut($());
        win.close;
      } catch (e) {}
      pump(0.2);
    }
    stopCpuBurners(burners);
  }

  var totalElapsed = +(nowSec() - totalT0).toFixed(3);
  var report = {
    tool: 'desktop_interaction_bench',
    mode: cfg.mode,
    cpu_load_threads: cfg.cpuLoadThreads,
    total_elapsed_s: totalElapsed,
    phases: phases,
  };

  if (cfg.json) {
    return JSON.stringify(report, null, 2);
  }
  var parts = [
    'DESKTOP_BENCH_DONE',
    'mode=' + cfg.mode,
    'cpu_load_threads=' + cfg.cpuLoadThreads,
    'total_elapsed_s=' + totalElapsed.toFixed(3),
  ];
  if (phases.drag) {
    parts.push('drag_hz=' + phases.drag.move_hz);
  }
  if (phases.resize) {
    parts.push('resize_hz=' + phases.resize.resize_hz);
  }
  if (phases.zoom) {
    parts.push('zoom_toggles=' + phases.zoom.zoom_toggles);
  }
  if (phases.mission_control) {
    parts.push('mc_rounds=' + phases.mission_control.rounds);
  }
  return parts.join(' ');
}
