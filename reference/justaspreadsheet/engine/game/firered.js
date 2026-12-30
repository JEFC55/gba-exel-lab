/* Pokémon FireRed for Excel — Authentic 240x160 GBA 60fps Engine
   Bit-exact 2004 ROM Maps (Pallet Town + Cerulean Cave B1F), ROM Collision,
   Full Battle System, Original 2004 OST/Cries/SFX, and Live 2-Way Excel Cheats! */
(() => {
  'use strict';

  const CW = 240, CH = 160;
  const canvas = document.getElementById('c');
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  ctx.imageSmoothingEnabled = false;

  const isTest = new URLSearchParams(location.search).get('test') === '1';

  // ------------------------------------------------------------------ Assets & Audio
  const IMG = {};
  const IMG_LIST = {
    pallet: '/assets/pallet_town_map.png',
    cerulean: '/assets/cerulean_cave_map.png',
    ow_red: '/assets/ow_red.png',
    ow_mew: '/assets/ow_mewtwo.png',
    cave_bg: '/assets/cave_bg.png',
    textbox: '/assets/textbox.png',
    hbox_en: '/assets/hbox_enemy.png',
    hbox_pl: '/assets/hbox_player.png',
    charmander: '/assets/charmander_back.png',
    charmeleon: '/assets/charmeleon_back.png',
    charizard: '/assets/charizard_back.png',
    charizard_shiny: '/assets/charizard_shiny_back.png',
    mewtwo: '/assets/mewtwo_front.png',
    fire: '/assets/anim_fire.png',
  };

  let MAPS = null;
  let PAL = null;

  // Web Audio API manager (100% original 2004 GBA FireRed OST, Cries & SFX)
  const SFX_URLS = {
    cry_charmander: '/assets/cry_charmander.mp3',
    cry_charizard: '/assets/cry_charizard.mp3',
    cry_mewtwo: '/assets/cry_mewtwo.mp3',
    ui: '/assets/sfx_ui.mp3',
    low_hp: '/assets/sfx_low_hp.mp3',
    psychic: '/assets/sfx_psychic.mp3',
    blast_burn: '/assets/sfx_blast_burn.mp3',
    fire_blast: '/assets/sfx_fire_blast.mp3',
    hit: '/assets/sfx_hit.mp3',
    faint: '/assets/sfx_faint.mp3',
    shine: '/assets/sfx_shine.mp3',
    sparkle: '/assets/sfx_sparkle.mp3',
    pb_throw: '/assets/sfx_pb_throw.mp3',
    pb_rel: '/assets/sfx_pb_rel.mp3',
    pb_bounce: '/assets/sfx_pb_bounce.mp3',
    pb_move: '/assets/sfx_pb_move.mp3',
    pb_lock: '/assets/sfx_pb_lock.mp3',
    pb_catch: '/assets/sfx_pb_catch.mp3',
    flee: '/assets/sfx_flee.mp3',
    restore: '/assets/sfx_restore.mp3',
  };
  const OST_URLS = {
    pallet: '/assets/ost_pallet.mp3',
    mewtwo: '/assets/ost_mewtwo.mp3',
    evo: '/assets/ost_evo.mp3',
    caught: '/assets/ost_caught.mp3',
  };

  const audio = {
    ac: null,
    bufs: {},
    ost: {},
    curOst: null,
    muted: false,
    bossMuted: false,
    lowHpTimer: 0,
    init() {
      try {
        this.ac = new (window.AudioContext || window.webkitAudioContext)();
        Object.entries(OST_URLS).forEach(([k, url]) => {
          const el = new Audio(url);
          el.loop = (k === 'pallet' || k === 'mewtwo' || k === 'evo');
          el.volume = 0.42;
          this.ost[k] = el;
        });
        Object.entries(SFX_URLS).forEach(async ([k, url]) => {
          try {
            const r = await fetch(url);
            const ab = await r.arrayBuffer();
            this.bufs[k] = await this.ac.decodeAudioData(ab);
          } catch (_) {}
        });
      } catch (_) {}
    },
    unlock() {
      if (this.ac && this.ac.state === 'suspended') this.ac.resume().catch(() => {});
      if (this.curOst && !this.muted && !this.bossMuted && this.ost[this.curOst]) {
        const el = this.ost[this.curOst];
        if (el.paused) el.play().catch(() => {});
      }
    },
    playOst(name, restart = false) {
      if (this.curOst === name && !restart) return;
      Object.values(this.ost).forEach((el) => { try { el.pause(); } catch (_) {} });
      this.curOst = name;
      if (!name || this.muted || this.bossMuted || isTest) return;
      const el = this.ost[name];
      if (el) {
        try {
          if (restart) el.currentTime = 0;
          el.volume = name === 'caught' ? 0.52 : 0.40;
          el.play().catch(() => {});
        } catch (_) {}
      }
    },
    stopOst() {
      this.curOst = null;
      Object.values(this.ost).forEach((el) => { try { el.pause(); } catch (_) {} });
    },
    playSfx(name, vol = 0.72) {
      if (this.muted || this.bossMuted || isTest || !this.ac || !this.bufs[name]) return;
      try {
        if (this.ac.state === 'suspended') this.ac.resume().catch(() => {});
        const s = this.ac.createBufferSource();
        s.buffer = this.bufs[name];
        const g = this.ac.createGain();
        g.gain.value = vol;
        s.connect(g);
        g.connect(this.ac.destination);
        s.start();
      } catch (_) {}
    },
    setMuted(m) {
      this.muted = m;
      if (m) Object.values(this.ost).forEach((el) => { try { el.pause(); } catch (_) {} });
      else if (this.curOst && !this.bossMuted) this.playOst(this.curOst, false);
    },
    setBoss(on) {
      this.bossMuted = on;
      if (on) Object.values(this.ost).forEach((el) => { try { el.pause(); } catch (_) {} });
      else if (this.curOst && !this.muted) this.playOst(this.curOst, false);
    },
    shutdown() {
      this.muted = true;
      this.curOst = null;
      Object.values(this.ost).forEach((el) => {
        try { el.pause(); el.src = ''; } catch (_) {}
      });
      if (this.ac) {
        try { this.ac.close(); } catch (_) {}
      }
    },
  };

  // ------------------------------------------------------------------ Game State
  const G = {
    t: 0,
    scene: 'pallet', // 'pallet' | 'cerulean' | 'battle'
    boss: false,
    // Overworld Red state
    rx: 6, ry: 9,
    fromX: 6, fromY: 9,
    toX: 6, toY: 9,
    moveT: 1,
    facing: 'down',
    walking: false,
    bannerT: 0,
    bannerTitle: 'PALLET TOWN',
    warpFlash: 0,
    owDialog: null, // [line1, line2]
    // Cerulean encounter sequence
    exclTimer: 0,
    shutterTimer: -1, // 0..0.65s horizontal GBA shutter wipe!
    // Partner Pokémon
    pSpecies: 'charmander', // 'charmander' | 'charmeleon' | 'charizard'
    pLv: 5,
    pHp: 19,
    pMaxHp: 19,
    pDispHp: 19,
    pMove: 'scratch',
    shiny: false,
    // Enemy Mewtwo
    eHp: 250,
    eMaxHp: 250,
    eDispHp: 250,
    eFainted: false,
    caught: false,
    catchGuaranteed: false,
    // Battle state machine
    bPhase: 'intro', // 'intro' | 'menu' | 'moves' | 'anim' | 'evo' | 'shiny_fx' | 'ball' | 'fainted' | 'undo' | 'caught'
    bTimer: 0,
    menuIdx: 0, // 0=FIGHT, 1=BAG, 2=POKéMON, 3=RUN
    moveIdx: 0,
    moves: ['scratch', 'ember', 'flamethrower', 'blast burn'],
    msg1: 'Wild MEWTWO appeared!',
    msg2: '',
    customDialog: '',
    // Active animations
    shakeT: 0,
    psychicT: 0,
    fireT: 0,
    firePower: 1,
    shinyT: 0,
    evoFrom: 'charmander',
    evoTo: 'charizard',
    evoTargetLv: 100,
    evoT: 0,
    faintY: 0,
    undoT: 0,
    ballT: 0,
    ballWillCatch: false,
    ballDone: false,
    ballSfxStep: 0,
    introPsychicDone: false,
    hintDismissed: false,
    // Input tracking (clean held vs single-frame edge consumption!)
    keys: {},
    pendingEdges: new Set(),
    frameEdges: new Set(),
    ready: false,
    dead: false,
  };

  function maxHpFor(lv, species) {
    if (lv >= 100) return 297;
    if (lv <= 5 && species === 'charmander') return 19;
    const base = species === 'charizard' ? 78 : (species === 'charmeleon' ? 58 : 39);
    return Math.max(19, Math.floor(((2 * base + 31) * lv) / 100) + lv + 10);
  }

  function speciesForLv(lv, cur) {
    if (lv >= 36) return 'charizard';
    if (lv >= 16) return cur === 'charizard' ? 'charizard' : 'charmeleon';
    return cur;
  }

  function justPressed(...names) {
    return names.some((k) => G.frameEdges.has(k));
  }
  function held(...names) {
    return names.some((k) => G.keys[k]);
  }

  // ------------------------------------------------------------------ Scene Transitions & Cheats
  function warpTo(mapName) {
    const target = (mapName === 'cerulean cave' || mapName === 'cerulean') ? 'cerulean' : 'pallet';
    G.scene = target;
    G.owDialog = null;
    G.exclTimer = 0;
    G.shutterTimer = -1;
    G.warpFlash = 0.28;
    G.bannerT = 0;
    G.moveT = 1;
    G.walking = false;
    if (target === 'pallet') {
      G.rx = G.fromX = G.toX = 6;
      G.ry = G.fromY = G.toY = 9;
      G.facing = 'down';
      G.bannerTitle = 'PALLET TOWN';
      audio.playOst('pallet', false);
    } else {
      G.rx = G.fromX = G.toX = 7;
      G.ry = G.fromY = G.toY = 15;
      G.facing = 'up';
      G.bannerTitle = 'CERULEAN CAVE';
      audio.playSfx('flee', 0.65);
      audio.playOst('pallet', false);
    }
  }

  function triggerMewtwoEncounter() {
    if (G.scene !== 'cerulean' || G.exclTimer > 0 || G.shutterTimer >= 0) return;
    G.rx = G.fromX = G.toX = 7;
    G.ry = G.fromY = G.toY = 13;
    G.facing = 'up';
    G.moveT = 1;
    G.exclTimer = 0.001;
    G.owDialog = ['MEWTWO: Mew!', ''];
    audio.playSfx('cry_mewtwo', 0.85);
  }

  function enterBattle() {
    G.scene = 'battle';
    G.shutterTimer = -1;
    G.exclTimer = 0;
    G.owDialog = null;
    G.eHp = G.eMaxHp = G.eDispHp = 250;
    G.eFainted = false;
    G.caught = false;
    G.faintY = 0;
    G.customDialog = '';
    G.introPsychicDone = false;
    G.bPhase = 'intro';
    G.bTimer = 0;
    G.msg1 = 'Wild MEWTWO used';
    G.msg2 = 'PSYCHIC!';
    G.psychicT = 0.95;
    G.shakeT = 0.45;
    audio.playOst('mewtwo', true);
    audio.playSfx('psychic', 0.85);
    // Psychic hits Lv 5 Charmander down to iconic 1/19 HP!
    if (G.pLv < 50) {
      G.pHp = 1;
    } else {
      G.pHp = Math.max(1, G.pHp - 38);
    }
  }

  function cheatSetLevel(lv) {
    lv = Math.max(1, Math.min(100, lv | 0));
    const nextSp = lv >= 36 ? 'charizard' : (lv >= 16 ? 'charmeleon' : G.pSpecies);
    const evolved = (nextSp !== G.pSpecies) || (lv === 100 && G.pLv < 100);
    G.evoFrom = G.pSpecies;
    G.evoTo = nextSp;
    G.evoTargetLv = lv;
    G.pLv = lv;
    const newMax = maxHpFor(lv, nextSp);
    G.pMaxHp = newMax;
    G.pHp = newMax;
    if (G.scene === 'battle' && evolved && !G.caught) {
      G.bPhase = 'evo';
      G.evoT = 0;
      G.msg1 = `What? ${G.evoFrom.toUpperCase()}`;
      G.msg2 = 'is evolving!';
      audio.playOst('evo', true);
    } else {
      G.pSpecies = nextSp;
      G.pDispHp = newMax;
      audio.playSfx('restore', 0.75);
      if (nextSp === 'charizard') audio.playSfx('cry_charizard', 0.75);
    }
  }

  function cheatSetShiny(on) {
    G.shiny = !!on;
    if (G.shiny && G.pSpecies !== 'charizard') {
      // Auto-upgrade to Charizard so Shiny Black Charizard always looks legendary!
      G.pSpecies = 'charizard';
      if (G.pLv < 36) G.pLv = 100;
      G.pMaxHp = G.pHp = G.pDispHp = maxHpFor(G.pLv, 'charizard');
    }
    if (G.shiny) {
      G.shinyT = 1.2;
      audio.playSfx('shine', 0.85);
      setTimeout(() => audio.playSfx('sparkle', 0.75), 180);
      if (G.scene === 'battle' && !G.caught) {
        G.msg1 = `A shiny ${G.pSpecies.toUpperCase()}`;
        G.msg2 = 'appeared!';
        if (G.bPhase === 'menu' || G.bPhase === 'moves') {
          G.bPhase = 'shiny_fx';
          G.bTimer = 0;
        }
      }
    }
  }

  function executePlayerMove(moveName) {
    G.pMove = moveName;
    if (G.scene !== 'battle' || G.caught || G.eFainted) return;
    G.bPhase = 'anim';
    G.bTimer = 0;
    const up = moveName.toUpperCase();
    G.msg1 = `${G.pSpecies.toUpperCase()} used`;
    G.msg2 = `${up}!`;
    if (moveName === 'blast burn') {
      G.fireT = 1.25;
      G.firePower = 2.0;
      G.shakeT = 0.95;
      audio.playSfx('blast_burn', 0.9);
      setTimeout(() => audio.playSfx('hit', 0.85), 350);
      const dmg = G.pLv >= 80 ? 250 : 120;
      G.eHp = Math.max(0, G.eHp - dmg);
    } else if (moveName === 'flamethrower' || moveName === 'ember') {
      G.fireT = 0.85;
      G.firePower = moveName === 'flamethrower' ? 1.3 : 0.7;
      G.shakeT = 0.45;
      audio.playSfx('fire_blast', 0.8);
      setTimeout(() => audio.playSfx('hit', 0.75), 250);
      const dmg = moveName === 'flamethrower' ? (G.pLv >= 80 ? 110 : 35) : (G.pLv >= 80 ? 55 : 15);
      G.eHp = Math.max(0, G.eHp - dmg);
    } else {
      G.shakeT = 0.30;
      audio.playSfx('hit', 0.75);
      const dmg = G.pLv >= 80 ? 45 : 6;
      G.eHp = Math.max(0, G.eHp - dmg);
    }
  }

  function cheatUndo() {
    if (G.scene !== 'battle') return;
    if (G.eFainted || G.eHp <= 0 || G.bPhase === 'fainted') {
      G.eFainted = false;
      G.eHp = 1;
      G.bPhase = 'undo';
      G.undoT = 0;
      G.msg1 = 'CTRL+Z! Wild MEWTWO';
      G.msg2 = 'survived with 1 HP!';
      audio.playSfx('restore', 0.85);
      audio.playOst('mewtwo', false);
    }
  }

  function throwPokeball(forceCatch = null, label = '') {
    if (G.scene !== 'battle' || G.caught) return;
    if (G.eFainted) {
      G.msg1 = 'MEWTWO fainted! Press';
      G.msg2 = 'CTRL+Z to undo!';
      return;
    }
    G.bPhase = 'ball';
    G.ballT = 0;
    G.ballDone = false;
    G.ballSfxStep = 0;
    G.ballWillCatch = (forceCatch !== null) ? !!forceCatch : !!G.catchGuaranteed;
    G.msg1 = label || (G.ballWillCatch ? 'catch_rate = TRUE!' : 'RED used');
    G.msg2 = G.ballWillCatch ? 'RED used POKé BALL!' : 'POKé BALL!';
    audio.playSfx('pb_throw', 0.85);
  }

  // ------------------------------------------------------------------ Bridge Poll & Commands
  function handleCmd(c) {
    if (!c || !c.type) return;
    if (c.type === 'cfg' && c.cfg) {
      const cf = c.cfg;
      G.pSpecies = cf.starter || 'charmander';
      G.pLv = cf.level || 5;
      G.pMaxHp = G.pHp = G.pDispHp = maxHpFor(G.pLv, G.pSpecies);
      G.shiny = !!cf.shiny;
      if (cf.sound === false) audio.setMuted(true);
      warpTo(cf.map || 'pallet town');
    } else if (c.type === 'set_map') {
      warpTo(c.map);
    } else if (c.type === 'start_mewtwo_battle') {
      enterBattle();
    } else if (c.type === 'set_level') {
      cheatSetLevel(c.lv);
    } else if (c.type === 'set_shiny') {
      cheatSetShiny(c.on);
    } else if (c.type === 'use_move') {
      executePlayerMove(c.move);
    } else if (c.type === 'undo') {
      cheatUndo();
    } else if (c.type === 'f9_reroll') {
      G.catchGuaranteed = !!c.val;
      if (G.scene === 'battle' && !G.caught && !G.eFainted) {
        throwPokeball(!!c.val, c.val ? 'F9 reroll... TRUE!' : 'F9 reroll... FALSE!');
      }
    } else if (c.type === 'set_catch_rate') {
      G.catchGuaranteed = !!c.val;
      if (c.auto_throw && G.scene === 'battle' && !G.caught && !G.eFainted) {
        throwPokeball(true, 'catch_rate = TRUE!');
      }
    } else if (c.type === 'dialog_text') {
      G.customDialog = String(c.text || '');
    } else if (c.type === 'boss') {
      G.boss = !!c.on;
      audio.setBoss(G.boss);
    } else if (c.type === 'capture_cells') {
      sendRealCells();
    } else if (c.type === 'shutdown') {
      dieCleanly();
    }
  }

  function dieCleanly() {
    if (G.dead) return;
    G.dead = true;
    audio.shutdown();
    try { window.close(); } catch (_) {}
  }

  function sendRealCells() {
    if (!PAL) return;
    const im = ctx.getImageData(0, 0, CW, CH).data;
    const out = new Uint8Array(CW * CH);
    const nPal = PAL.length;
    for (let i = 0, p = 0; i < CW * CH; i++, p += 4) {
      const r = im[p], g = im[p + 1], b = im[p + 2];
      let best = 0, bestD = 1e9;
      for (let k = 0; k < nPal; k++) {
        const dr = r - PAL[k][0], dg = g - PAL[k][1], db = b - PAL[k][2];
        const d = dr * dr + dg * dg + db * db;
        if (d < bestD) { bestD = d; best = k; if (d === 0) break; }
      }
      out[i] = best;
    }
    fetch('/modo?m=celulas', { method: 'POST', body: out }).catch(() => {});
  }

  let pollFails = 0;
  async function pollBridge() {
    if (G.dead) return;
    let delay = 16;
    try {
      const r = await fetch('/t');
      if (!r.ok) throw new Error('status');
      const d = await r.json();
      pollFails = 0;
      if (d.quit) { dieCleanly(); return; }
      G.keys = d.teclas || {};
      if (Array.isArray(d.edges)) {
        d.edges.forEach((k) => G.pendingEdges.add(k));
      }
      if (Object.keys(G.keys).length > 0 || (d.edges && d.edges.length > 0)) audio.unlock();
      if (Array.isArray(d.cmd)) d.cmd.forEach(handleCmd);
    } catch (_) {
      pollFails++;
      delay = 80;
      if (pollFails >= 15) { dieCleanly(); return; }
    }
    if (!G.dead) setTimeout(pollBridge, delay);
  }

  function pushState() {
    if (G.dead) return;
    const payload = {
      ready: G.ready,
      scene: G.scene,
      rx: Math.round(G.rx),
      ry: Math.round(G.ry),
      walking: G.walking,
      excl: G.exclTimer > 0,
      p_name: G.pSpecies,
      p_lv: G.pLv,
      p_hp: Math.round(G.pDispHp),
      p_mhp: G.pMaxHp,
      p_move: G.pMove,
      shiny: G.shiny,
      e_hp: Math.round(G.eDispHp),
      e_mhp: G.eMaxHp,
      e_fainted: G.eFainted,
      caught: G.caught,
    };
    fetch('/estado', { method: 'POST', body: JSON.stringify(payload) }).catch(() => {});
    if (!G.dead) setTimeout(pushState, 80);
  }

  // ------------------------------------------------------------------ Update Loop
  function updateOverworld(dt) {
    G.bannerT += dt;
    if (G.warpFlash > 0) G.warpFlash = Math.max(0, G.warpFlash - dt);

    // Cerulean Cave Mewtwo encounter sequence!
    if (G.exclTimer > 0) {
      G.exclTimer += dt;
      if (G.exclTimer >= 0.72 && G.shutterTimer < 0) {
        G.shutterTimer = 0;
      }
    }
    if (G.shutterTimer >= 0) {
      G.shutterTimer += dt;
      if (G.shutterTimer >= 0.62) {
        enterBattle();
      }
      return;
    }

    // Dismiss sign dialog on Z / Enter / Space / X
    if (G.owDialog) {
      if (justPressed('Z', 'ENTER', 'SPACE', 'X')) {
        audio.playSfx('ui', 0.65);
        G.owDialog = null;
      }
      return;
    }

    // Tile-by-tile GBA walking
    if (G.moveT < 1) {
      G.moveT = Math.min(1, G.moveT + dt * 5.2);
      G.rx = G.fromX + (G.toX - G.fromX) * G.moveT;
      G.ry = G.fromY + (G.toY - G.fromY) * G.moveT;
      G.walking = true;
      if (G.moveT >= 1) {
        G.rx = G.toX;
        G.ry = G.toY;
        // Auto-trigger Mewtwo when stepping directly in front of him at (7, 13)!
        if (G.scene === 'cerulean' && G.rx === 7 && G.ry === 13) {
          triggerMewtwoEncounter();
        }
      }
      return;
    }
    G.walking = false;

    const meta = MAPS[G.scene];
    let dx = 0, dy = 0, nf = null;
    if (held('UP', 'W')) { dy = -1; nf = 'up'; }
    else if (held('DOWN', 'S')) { dy = 1; nf = 'down'; }
    else if (held('LEFT', 'A')) { dx = -1; nf = 'left'; }
    else if (held('RIGHT', 'D')) { dx = 1; nf = 'right'; }

    if (nf) {
      G.hintDismissed = true;
      G.facing = nf;
      const nx = G.rx + dx, ny = G.ry + dy;
      // Walking off north exit of Pallet Town (y < 0) warps to Cerulean Cave as a fun shortcut!
      if (G.scene === 'pallet' && ny < 0) {
        warpTo('cerulean');
        return;
      }
      if (nx >= 0 && nx < meta.w && ny >= 0 && ny < meta.h) {
        const c = meta.col[ny][nx];
        if (c === 0) {
          G.fromX = G.rx; G.fromY = G.ry;
          G.toX = nx; G.toY = ny;
          G.moveT = 0;
          G.walking = true;
        } else if (c === 2 && G.scene === 'cerulean') {
          triggerMewtwoEncounter();
        }
      }
    }

    // Interact with signs / doors / Mewtwo on Z / Enter / Space
    if (justPressed('Z', 'ENTER', 'SPACE')) {
      const fdx = G.facing === 'left' ? -1 : (G.facing === 'right' ? 1 : 0);
      const fdy = G.facing === 'up' ? -1 : (G.facing === 'down' ? 1 : 0);
      const tx = Math.round(G.rx) + fdx, ty = Math.round(G.ry) + fdy;
      if (G.scene === 'cerulean' && tx === 7 && ty === 12) {
        triggerMewtwoEncounter();
        return;
      }
      if (G.scene === 'pallet' && meta.signs) {
        const s = meta.signs.find((o) => Math.abs(o.x - tx) <= 1 && Math.abs(o.y - ty) <= 1);
        if (s) {
          audio.playSfx('ui', 0.65);
          G.owDialog = s.lines;
        }
      }
    }
  }

  function updateBattle(dt) {
    G.bTimer += dt;
    if (G.shakeT > 0) G.shakeT = Math.max(0, G.shakeT - dt);
    if (G.psychicT > 0) G.psychicT = Math.max(0, G.psychicT - dt);
    if (G.fireT > 0) G.fireT = Math.max(0, G.fireT - dt);
    if (G.shinyT > 0) G.shinyT = Math.max(0, G.shinyT - dt);

    // Smooth GBA HP bar drain/fill
    const spdP = Math.max(25, Math.abs(G.pHp - G.pDispHp) * 3.8);
    if (G.pDispHp > G.pHp) G.pDispHp = Math.max(G.pHp, G.pDispHp - spdP * dt);
    else if (G.pDispHp < G.pHp) G.pDispHp = Math.min(G.pHp, G.pDispHp + spdP * dt);

    const spdE = Math.max(50, Math.abs(G.eHp - G.eDispHp) * 3.5);
    if (G.eDispHp > G.eHp) G.eDispHp = Math.max(G.eHp, G.eDispHp - spdE * dt);
    else if (G.eDispHp < G.eHp) G.eDispHp = Math.min(G.eHp, G.eDispHp + spdE * dt);

    // Low-HP alarm beep when player HP <= 20% and in active battle!
    if (!G.caught && G.bPhase !== 'evo' && G.pDispHp / G.pMaxHp <= 0.22) {
      audio.lowHpTimer += dt;
      if (audio.lowHpTimer >= 0.72) {
        audio.lowHpTimer = 0;
        audio.playSfx('low_hp', 0.45);
      }
    } else {
      audio.lowHpTimer = 0.5;
    }

    // Quick-throw Poké Ball shortcut (P)
    if (justPressed('P') && (G.bPhase === 'menu' || G.bPhase === 'moves')) {
      throwPokeball();
      return;
    }

    if (G.bPhase === 'intro') {
      if (G.bTimer >= 1.25) {
        G.bPhase = 'menu';
        G.bTimer = 0;
        G.msg1 = 'What will';
        G.msg2 = `${G.pSpecies.toUpperCase()} do?`;
      }
    } else if (G.bPhase === 'menu') {
      if (justPressed('RIGHT', 'D')) { G.menuIdx = (G.menuIdx % 2 === 0) ? G.menuIdx + 1 : G.menuIdx; audio.playSfx('ui', 0.6); }
      if (justPressed('LEFT', 'A'))  { G.menuIdx = (G.menuIdx % 2 === 1) ? G.menuIdx - 1 : G.menuIdx; audio.playSfx('ui', 0.6); }
      if (justPressed('DOWN', 'S'))  { G.menuIdx = (G.menuIdx < 2) ? G.menuIdx + 2 : G.menuIdx; audio.playSfx('ui', 0.6); }
      if (justPressed('UP', 'W'))    { G.menuIdx = (G.menuIdx >= 2) ? G.menuIdx - 2 : G.menuIdx; audio.playSfx('ui', 0.6); }
      if (justPressed('X')) { throwPokeball(); return; }
      if (justPressed('Z', 'ENTER', 'SPACE')) {
        audio.playSfx('ui', 0.7);
        if (G.menuIdx === 0) {
          G.bPhase = 'moves';
          G.moveIdx = Math.max(0, G.moves.indexOf(G.pMove));
        } else if (G.menuIdx === 1) {
          throwPokeball();
        } else if (G.menuIdx === 2) {
          G.bPhase = 'shiny_fx';
          G.bTimer = 0;
          G.msg1 = 'TIP: Type 100 in lv cell';
          G.msg2 = 'or Fill Color Black!';
        } else if (G.menuIdx === 3) {
          audio.playSfx('flee', 0.75);
          warpTo('cerulean');
        }
      }
    } else if (G.bPhase === 'moves') {
      if (justPressed('RIGHT', 'D')) { G.moveIdx = (G.moveIdx % 2 === 0) ? G.moveIdx + 1 : G.moveIdx; audio.playSfx('ui', 0.6); }
      if (justPressed('LEFT', 'A'))  { G.moveIdx = (G.moveIdx % 2 === 1) ? G.moveIdx - 1 : G.moveIdx; audio.playSfx('ui', 0.6); }
      if (justPressed('DOWN', 'S'))  { G.moveIdx = (G.moveIdx < 2) ? G.moveIdx + 2 : G.moveIdx; audio.playSfx('ui', 0.6); }
      if (justPressed('UP', 'W'))    { G.moveIdx = (G.moveIdx >= 2) ? G.moveIdx - 2 : G.moveIdx; audio.playSfx('ui', 0.6); }
      if (justPressed('X', 'BACK'))  { audio.playSfx('ui', 0.6); G.bPhase = 'menu'; }
      if (justPressed('Z', 'ENTER', 'SPACE')) {
        audio.playSfx('ui', 0.7);
        executePlayerMove(G.moves[G.moveIdx]);
      }
    } else if (G.bPhase === 'evo') {
      G.evoT += dt;
      if (G.evoT >= 1.55) {
        G.pSpecies = G.evoTo;
        G.pDispHp = G.pMaxHp;
        G.msg1 = `${G.evoFrom.toUpperCase()} evolved`;
        G.msg2 = `into ${G.pSpecies.toUpperCase()}!`;
        G.bPhase = 'shiny_fx';
        G.bTimer = 0;
        audio.playSfx('cry_charizard', 0.85);
        audio.playOst('mewtwo', false);
      }
    } else if (G.bPhase === 'shiny_fx') {
      if (G.bTimer >= 1.25 || justPressed('Z', 'ENTER', 'SPACE')) {
        G.bPhase = 'menu';
        G.bTimer = 0;
        G.msg1 = 'What will';
        G.msg2 = `${G.pSpecies.toUpperCase()} do?`;
      }
    } else if (G.bPhase === 'anim') {
      if (G.bTimer >= 1.28) {
        if (G.eHp <= 0) {
          G.eFainted = true;
          G.bPhase = 'fainted';
          G.bTimer = 0;
          G.msg1 = 'A critical hit!';
          G.msg2 = 'Wild MEWTWO fainted!';
          audio.playSfx('faint', 0.85);
          audio.stopOst(); // Iconic comedic dead silence!
        } else {
          G.bPhase = 'menu';
          G.bTimer = 0;
          G.msg1 = 'What will';
          G.msg2 = `${G.pSpecies.toUpperCase()} do?`;
        }
      }
    } else if (G.bPhase === 'fainted') {
      G.faintY = Math.min(72, G.faintY + dt * 210);
      if (justPressed('Z', 'ENTER', 'SPACE')) {
        G.msg1 = 'Too strong! Press CTRL+Z';
        G.msg2 = 'to undo MEWTWO faint!';
      }
    } else if (G.bPhase === 'undo') {
      G.undoT += dt;
      G.faintY = Math.max(0, 72 * (1 - Math.min(1, G.undoT / 0.35)));
      if (G.undoT >= 1.15) {
        G.bPhase = 'menu';
        G.bTimer = 0;
        G.msg1 = 'What will';
        G.msg2 = `${G.pSpecies.toUpperCase()} do?`;
      }
    } else if (G.bPhase === 'ball') {
      G.ballT += dt;
      if (G.ballT >= 0.30 && G.ballSfxStep === 0) { G.ballSfxStep = 1; audio.playSfx('pb_rel', 0.8); }
      if (G.ballT >= 0.52 && G.ballSfxStep === 1) { G.ballSfxStep = 2; audio.playSfx('pb_bounce', 0.75); }
      if (G.ballT >= 0.85 && G.ballSfxStep === 2) { G.ballSfxStep = 3; audio.playSfx('pb_move', 0.75); }
      if (G.ballT >= 1.25 && G.ballSfxStep === 3) { G.ballSfxStep = 4; audio.playSfx('pb_move', 0.75); }
      if (G.ballWillCatch) {
        if (G.ballT >= 1.65 && G.ballSfxStep === 4) { G.ballSfxStep = 5; audio.playSfx('pb_move', 0.75); }
        if (G.ballT >= 2.00 && !G.ballDone) {
          G.ballDone = true;
          G.caught = true;
          G.bPhase = 'caught';
          G.bTimer = 0;
          G.msg1 = 'Gotcha! MEWTWO';
          G.msg2 = 'was caught!';
          audio.playSfx('pb_lock', 0.9);
          audio.playOst('caught', true);
        }
      } else {
        if (G.ballT >= 1.55 && !G.ballDone) {
          G.ballDone = true;
          audio.playSfx('pb_rel', 0.8);
          G.msg1 = 'Aargh! Almost had it!';
          G.msg2 = 'Edit catch_rate -> =TRUE';
        }
        if (G.ballT >= 2.35) {
          G.bPhase = 'menu';
          G.bTimer = 0;
          G.msg1 = 'What will';
          G.msg2 = `${G.pSpecies.toUpperCase()} do?`;
        }
      }
    }
  }

  // ------------------------------------------------------------------ Drawing Helpers
  function gbaText(str, x, y, sz = 11, col = '#383838', shadow = '#D0D0C8', align = 'left') {
    ctx.font = `${sz}px PkmnFR, monospace`;
    ctx.textAlign = align;
    ctx.textBaseline = 'top';
    ctx.fillStyle = shadow;
    ctx.fillText(str, Math.round(x) + 1, Math.round(y) + 1);
    ctx.fillStyle = col;
    ctx.fillText(str, Math.round(x), Math.round(y));
  }

  function drawHpBar(x, y, w, frac) {
    frac = Math.max(0, Math.min(1, frac));
    ctx.fillStyle = '#505850';
    ctx.fillRect(x, y, w, 3);
    const fill = Math.round(w * frac);
    if (fill > 0) {
      const topC = frac > 0.5 ? '#58D868' : (frac > 0.2 ? '#F8C830' : '#F05038');
      const botC = frac > 0.5 ? '#70F880' : (frac > 0.2 ? '#F8E050' : '#F87058');
      ctx.fillStyle = topC;
      ctx.fillRect(x, y, fill, 1);
      ctx.fillStyle = botC;
      ctx.fillRect(x, y + 1, fill, 2);
    }
  }

  function drawPokeball(x, y, ang = 0, scale = 1, openBeam = false, locked = false) {
    ctx.save();
    ctx.translate(Math.round(x), Math.round(y));
    ctx.rotate((ang * Math.PI) / 180);
    ctx.scale(scale, scale);
    const r = 6;
    ctx.beginPath();
    ctx.arc(0, 0, r + 1, 0, Math.PI * 2);
    ctx.fillStyle = '#141418';
    ctx.fill();
    ctx.beginPath();
    ctx.arc(0, 0, r, Math.PI, Math.PI * 2);
    ctx.fillStyle = locked ? '#AA3830' : '#E83830';
    ctx.fill();
    ctx.beginPath();
    ctx.arc(0, 0, r, 0, Math.PI);
    ctx.fillStyle = locked ? '#C8C8C8' : '#F8F8F8';
    ctx.fill();
    ctx.fillStyle = '#18181C';
    ctx.fillRect(-r, -1, r * 2, 2);
    ctx.beginPath();
    ctx.arc(0, 0, 2.4, 0, Math.PI * 2);
    ctx.fillStyle = '#18181C';
    ctx.fill();
    ctx.beginPath();
    ctx.arc(0, 0, 1.4, 0, Math.PI * 2);
    ctx.fillStyle = openBeam ? '#FF5050' : (locked ? '#D0D0D0' : '#FFFFFF');
    ctx.fill();
    ctx.restore();
  }

  function drawStar(x, y, r, col = '#FFE840') {
    ctx.fillStyle = col;
    ctx.fillRect(Math.round(x - r), Math.round(y), r * 2 + 1, 1);
    ctx.fillRect(Math.round(x), Math.round(y - r), 1, r * 2 + 1);
    if (r >= 3) {
      ctx.fillStyle = '#FFFFFF';
      ctx.fillRect(Math.round(x), Math.round(y), 1, 1);
    }
  }

  function drawOwDialog(l1, l2) {
    ctx.fillStyle = '#485870';
    ctx.fillRect(4, 114, 232, 42);
    ctx.fillStyle = '#F8F8F8';
    ctx.fillRect(7, 117, 226, 36);
    ctx.strokeStyle = '#90A0B0';
    ctx.lineWidth = 1;
    ctx.strokeRect(7.5, 117.5, 225, 35);
    gbaText(l1, 14, 122, 12, '#383838', '#D0D0C8');
    if (l2) gbaText(l2, 14, 136, 12, '#383838', '#D0D0C8');
    const ty = 143 + (Math.floor(G.t * 5) % 2);
    ctx.fillStyle = '#E84038';
    ctx.beginPath();
    ctx.moveTo(220, ty); ctx.lineTo(226, ty); ctx.lineTo(223, ty + 4); ctx.closePath();
    ctx.fill();
  }

  function drawLocationBanner(title, t) {
    if (t > 2.4) return;
    let u = 1;
    if (t < 0.25) u = t / 0.25;
    else if (t > 2.05) u = (2.4 - t) / 0.35;
    const y = Math.round(-22 + 25 * u);
    ctx.fillStyle = '#506078';
    ctx.fillRect(2, y, 108, 20);
    ctx.fillStyle = '#F0F4F8';
    ctx.fillRect(4, y + 2, 104, 16);
    if (y >= -4) gbaText(title, 10, y + 5, 10, '#383838', '#D0D0D0');
  }

  function drawRedSprite(sx, sy) {
    const step = G.walking ? (Math.floor(G.t * 8.5) % 4) : 0;
    let fi = 0, flip = false;
    if (G.facing === 'down') fi = [0, 3, 0, 4][step];
    else if (G.facing === 'up') fi = [1, 5, 1, 6][step];
    else if (G.facing === 'left') fi = [2, 7, 2, 8][step];
    else { fi = [2, 7, 2, 8][step]; flip = true; }
    ctx.save();
    if (flip) {
      ctx.translate(Math.round(sx) + 16, Math.round(sy));
      ctx.scale(-1, 1);
      ctx.drawImage(IMG.ow_red, fi * 16, 0, 16, 32, 0, 0, 16, 32);
    } else {
      ctx.drawImage(IMG.ow_red, fi * 16, 0, 16, 32, Math.round(sx), Math.round(sy), 16, 32);
    }
    ctx.restore();
  }

  // ------------------------------------------------------------------ Render Scenes
  function renderOverworld() {
    const isPal = (G.scene === 'pallet');
    const mapImg = isPal ? IMG.pallet : IMG.cerulean;
    const rxPx = Math.round(G.rx * 16);
    const ryPx = Math.round(G.ry * 16);
    let cx0 = Math.max(0, Math.min(mapImg.width - CW, rxPx - CW / 2 + 8));
    let cy0 = Math.max(0, Math.min(mapImg.height - CH, ryPx - CH / 2 + 8));
    if (!isPal && G.rx <= 11 && G.ry >= 11 && G.ry <= 16) {
      // Frame Mewtwo's iconic rocky island cleanly while on the central island!
      cx0 = Math.max(0, Math.min(mapImg.width - CW, 7 * 16 - CW / 2 + 8));
      cy0 = Math.max(0, Math.min(mapImg.height - CH, 12 * 16 - 54));
    }
    ctx.drawImage(mapImg, Math.round(cx0), Math.round(cy0), CW, CH, 0, 0, CW, CH);

    // Subtle animated overworld life (water shimmer in Cerulean Cave)
    if (!isPal && Math.floor(G.t * 3) % 2 === 1) {
      ctx.fillStyle = 'rgba(180, 220, 255, 0.08)';
      ctx.fillRect(0, 0, CW, CH);
    }

    // Mewtwo overworld sprite at exact ROM tile (7, 12)
    if (!isPal) {
      const mx = 7 * 16 - Math.round(cx0);
      const my = 12 * 16 - Math.round(cy0);
      ctx.drawImage(IMG.ow_mew, mx, my);
      if (G.exclTimer > 0) {
        const bx = mx + 2, by = my - 17;
        ctx.fillStyle = '#F8F8F8';
        ctx.fillRect(bx, by, 12, 13);
        ctx.strokeStyle = '#282830';
        ctx.strokeRect(bx + 0.5, by + 0.5, 11, 12);
        ctx.fillStyle = '#E02424';
        ctx.fillRect(bx + 5, by + 2, 2, 6);
        ctx.fillRect(bx + 5, by + 9, 2, 2);
      }
    }

    // Red sprite
    drawRedSprite(rxPx - cx0, ryPx - cy0 - 16);

    // Location banner
    drawLocationBanner(G.bannerTitle, G.bannerT);

    // Subtle first-visit prompt in Pallet Town
    if (isPal && !G.hintDismissed && !G.owDialog && G.t > 2.6 && G.t < 8.5) {
      ctx.fillStyle = 'rgba(20, 32, 48, 0.80)';
      ctx.fillRect(8, 142, 224, 14);
      gbaText('ARROWS: WALK   MAP CELL: CERULEAN CAVE', 120, 144, 8, '#FEF08A', '#111827', 'center');
    }

    // Sign or Mewtwo dialog box
    if (G.owDialog) drawOwDialog(G.owDialog[0], G.owDialog[1]);

    // Warp white flash
    if (G.warpFlash > 0) {
      ctx.fillStyle = `rgba(255,255,255,${Math.min(1, G.warpFlash / 0.28)})`;
      ctx.fillRect(0, 0, CW, CH);
    }

    // Iconic 2004 GBA Horizontal Shutter Battle Transition!
    if (G.shutterTimer >= 0) {
      const u = G.shutterTimer / 0.62;
      if (u < 0.28) {
        if (Math.floor(u * 24) % 2 === 0) {
          ctx.fillStyle = 'rgba(255,255,255,0.75)';
          ctx.fillRect(0, 0, CW, CH);
        }
      } else {
        const v = (u - 0.28) / 0.72;
        const wBar = Math.round(CW * Math.min(1, v * 1.15));
        ctx.fillStyle = '#000000';
        for (let row = 0; row < CH; row += 16) {
          if ((row / 16) % 2 === 0) ctx.fillRect(0, row, wBar, 16);
          else ctx.fillRect(CW - wBar, row, wBar, 16);
        }
      }
    }
  }

  function renderBattle() {
    ctx.drawImage(IMG.cave_bg, 0, 0);
    ctx.drawImage(IMG.textbox, 0, 112);

    const sdx = G.shakeT > 0 ? Math.round((G.shakeT * 5) * (Math.floor(G.t * 48) % 2 === 0 ? 1 : -1)) : 0;
    const sdy = G.shakeT > 0 ? Math.round((G.shakeT * 3) * (Math.floor(G.t * 36) % 2 === 0 ? 1 : -1)) : 0;

    // Wild Mewtwo
    let mewVis = true, mewScale = 1, mewY = 10 + sdy + G.faintY;
    if (G.faintY >= 68) mewVis = false;
    if (G.caught) mewVis = false;
    if (G.bPhase === 'ball' && G.ballT >= 0.30 && !G.ballDone) {
      const u = Math.min(1, (G.ballT - 0.30) / 0.18);
      mewScale = Math.max(0.05, 1 - u);
      if (u >= 0.92) mewVis = false;
    }
    if (mewVis) {
      const bob = (!G.eFainted && G.bPhase !== 'undo') ? Math.round(Math.sin(G.t * 4.2) * 1.2) : 0;
      const mx = 145 + sdx + Math.round((1 - mewScale) * 32);
      const my = mewY + bob + Math.round((1 - mewScale) * 32);
      ctx.save();
      ctx.beginPath();
      ctx.rect(0, 0, CW, 112);
      ctx.clip();
      ctx.drawImage(IMG.mewtwo, mx, my, Math.round(64 * mewScale), Math.round(64 * mewScale));
      if (G.fireT > 0 && Math.floor(G.t * 24) % 2 === 0) {
        ctx.globalCompositeOperation = 'source-atop';
        ctx.fillStyle = 'rgba(255, 160, 80, 0.55)';
        ctx.fillRect(mx, my, 64, 64);
      }
      ctx.restore();
    }

    // Player Pokémon (Charmander / Charmeleon / Charizard / Shiny Black Charizard)
    let pImg = IMG[G.pSpecies] || IMG.charmander;
    if (G.shiny && G.pSpecies === 'charizard') pImg = IMG.charizard_shiny;
    let pScale = 1, whiteEvo = false;
    if (G.bPhase === 'evo') {
      const u = Math.min(1, G.evoT / 1.55);
      const cyc = Math.floor(G.evoT * (5 + 14 * u)) % 2;
      pImg = cyc === 0 ? (IMG[G.evoFrom] || IMG.charmander) : (IMG[G.evoTo] || IMG.charizard);
      pScale = 0.88 + 0.16 * u;
      whiteEvo = true;
    }
    const px = 36 + sdx, py = 50 + sdy;
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, CW, 112);
    ctx.clip();
    if (whiteEvo) {
      // Pure white GBA evolution silhouette
      const off = document.createElement('canvas');
      off.width = 64; off.height = 64;
      const oc = off.getContext('2d');
      oc.drawImage(pImg, 0, 0);
      oc.globalCompositeOperation = 'source-in';
      oc.fillStyle = '#FFFFFF';
      oc.fillRect(0, 0, 64, 64);
      ctx.drawImage(off, px, py - Math.round((pScale - 1) * 32), Math.round(64 * pScale), Math.round(64 * pScale));
    } else {
      ctx.drawImage(pImg, px, py);
    }
    ctx.restore();

    // Psychic expanding rings
    if (G.psychicT > 0) {
      const u = 1 - G.psychicT / 0.95;
      for (let k = 0; k < 3; k++) {
        const uk = (u + k * 0.25) % 1;
        ctx.strokeStyle = k % 2 === 0 ? '#D858F8' : '#7098F8';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.ellipse(68, 86, 8 + uk * 30, 4 + uk * 18, 0, 0, Math.PI * 2);
        ctx.stroke();
      }
    }

    // Shiny golden stars burst
    if (G.shinyT > 0) {
      const u = 1 - G.shinyT / 1.2;
      for (let k = 0; k < 8; k++) {
        const ang = k * Math.PI / 4 + u * 2.5;
        drawStar(68 + Math.cos(ang) * (10 + 30 * u), 78 + Math.sin(ang) * (8 + 24 * u), u < 0.6 ? 3 : 2, '#FFE848');
      }
    }

    // Blast Burn / Fire vortex
    if (G.fireT > 0) {
      const u = 1 - G.fireT / 1.25;
      ctx.fillStyle = `rgba(255, 110, 20, ${0.26 * Math.sin(Math.PI * Math.min(1, u))})`;
      ctx.fillRect(0, 0, CW, 112);
      const frames = Math.max(1, Math.floor(IMG.fire.height / 32));
      const count = Math.round(9 * G.firePower);
      for (let k = 0; k < count; k++) {
        const fi = (Math.floor(G.t * 18) + k) % frames;
        const fx = 142 + Math.round(Math.sin(k * 2.1 + G.t * 12) * 24);
        const fy = 22 + Math.round(Math.cos(k * 1.7 + G.t * 9) * 18) - Math.round(10 * u);
        ctx.drawImage(IMG.fire, 0, fi * 32, 32, 32, fx, fy, 36, 36);
      }
    }

    // Poké Ball throw / wobble / Gotcha! stars
    if (G.bPhase === 'ball' || G.caught) {
      const bxT = 176, byT = 62;
      if (G.caught) {
        drawPokeball(bxT, byT, 0, 1, false, true);
        if (G.bTimer < 0.85) {
          const u = G.bTimer / 0.85;
          [[-14, -12], [0, -18], [14, -12]].forEach(([dx, dy]) => {
            drawStar(bxT + dx * (0.4 + 0.8 * u), byT + dy * (0.4 + 0.9 * u) + 6 * u * u, u < 0.6 ? 3 : 2);
          });
        }
      } else {
        const dt = G.ballT;
        if (dt < 0.30) {
          const u = dt / 0.30;
          drawPokeball(42 + (bxT - 42) * u, 92 + (34 - 92) * u - 34 * Math.sin(Math.PI * u), -u * 540);
        } else if (dt < 0.50) {
          const u = (dt - 0.30) / 0.20;
          ctx.fillStyle = 'rgba(255, 110, 120, 0.85)';
          ctx.beginPath();
          ctx.arc(bxT, 34, Math.round(18 * Math.sin(Math.PI * u)), 0, Math.PI * 2);
          ctx.fill();
          drawPokeball(bxT, 34, 0, 1, true);
        } else if (dt < 0.72) {
          const u = (dt - 0.50) / 0.22;
          const by = u < 0.65 ? 34 + (byT - 34) * u * u : byT - 10 * Math.sin(Math.PI * (u - 0.65) / 0.35);
          drawPokeball(bxT, by);
        } else if (!G.ballWillCatch && G.ballDone) {
          const u = Math.min(1, (dt - 1.55) / 0.22);
          ctx.fillStyle = 'rgba(255,255,255,0.9)';
          ctx.beginPath();
          ctx.arc(bxT, byT, Math.round(22 * Math.sin(Math.PI * u)), 0, Math.PI * 2);
          ctx.fill();
        } else {
          const wt = dt - 0.72;
          const ang = 26 * Math.sin(wt * 16) * ((wt % 0.40) < 0.24 ? 1 : 0);
          drawPokeball(bxT + ang * 0.12, byT, ang);
        }
      }
    }

    // Bit-exact GBA Healthboxes!
    ctx.drawImage(IMG.hbox_en, 13, 16);
    gbaText('MEWTWO', 20, 20, 10);
    gbaText('70', 78, 21, 10);
    drawHpBar(48, 33, 48, G.eDispHp / G.eMaxHp);
    if (G.caught) drawPokeball(18, 35, 0, 0.55);

    ctx.drawImage(IMG.hbox_pl, 126, 72);
    const pNm = G.pSpecies.toUpperCase();
    gbaText(pNm, pNm.length >= 9 ? 137 : 141, 76, pNm.length >= 10 ? 9 : 10);
    gbaText(String(G.pLv), 201, 77, 10);
    drawHpBar(170, 89, 48, G.pDispHp / G.pMaxHp);
    gbaText(String(Math.round(G.pDispHp)), 190, 96, 10, '#383838', '#D0D0C8', 'right');
    gbaText(String(G.pMaxHp), 201, 96, 10);
    ctx.fillStyle = '#40C8F8';
    ctx.fillRect(158, 106, G.pLv >= 100 ? 64 : 18, 2);

    // Bottom Dialog Box OR Authentic GBA 4-Option Battle Menu!
    if (G.customDialog) {
      const s = G.customDialog.toUpperCase();
      let l1 = s, l2 = '';
      if (s.length > 22) {
        let cut = s.lastIndexOf(' ', 22);
        if (cut < 0) cut = 22;
        l1 = s.slice(0, cut);
        l2 = s.slice(cut).trim();
      }
      gbaText(l1, 14, 122, 12, '#F8F8F8', '#606870');
      if (l2) gbaText(l2, 14, 138, 12, '#F8F8F8', '#606870');
    } else if (G.bPhase === 'menu') {
      gbaText(G.msg1, 14, 122, 11, '#F8F8F8', '#606870');
      gbaText(G.msg2, 14, 138, 11, '#F8F8F8', '#606870');
      // GBA Right Action Menu Box
      ctx.fillStyle = '#485060';
      ctx.fillRect(122, 114, 114, 44);
      ctx.fillStyle = '#F8F8F8';
      ctx.fillRect(125, 117, 108, 38);
      const opts = ['FIGHT', 'BAG', 'POKéMON', 'RUN'];
      opts.forEach((op, idx) => {
        const ox = 136 + (idx % 2) * 52;
        const oy = 123 + Math.floor(idx / 2) * 16;
        gbaText(op, ox, oy, 10, '#383838', '#D0D0C8');
        if (idx === G.menuIdx) {
          ctx.fillStyle = '#E84038';
          ctx.beginPath();
          ctx.moveTo(ox - 7, oy + 1); ctx.lineTo(ox - 2, oy + 5); ctx.lineTo(ox - 7, oy + 9); ctx.closePath();
          ctx.fill();
        }
      });
    } else if (G.bPhase === 'moves') {
      ctx.fillStyle = '#485060';
      ctx.fillRect(4, 114, 232, 44);
      ctx.fillStyle = '#F8F8F8';
      ctx.fillRect(7, 117, 226, 38);
      G.moves.forEach((mv, idx) => {
        const ox = 20 + (idx % 2) * 112;
        const oy = 123 + Math.floor(idx / 2) * 16;
        gbaText(mv.toUpperCase(), ox, oy, 10, '#383838', '#D0D0C8');
        if (idx === G.moveIdx) {
          ctx.fillStyle = '#E84038';
          ctx.beginPath();
          ctx.moveTo(ox - 8, oy + 1); ctx.lineTo(ox - 3, oy + 5); ctx.lineTo(ox - 8, oy + 9); ctx.closePath();
          ctx.fill();
        }
      });
    } else {
      gbaText(G.msg1, 14, 122, 12, '#F8F8F8', '#606870');
      if (G.msg2) gbaText(G.msg2, 14, 138, 12, '#F8F8F8', '#606870');
      const ty = 144 + (Math.floor(G.t * 5) % 2);
      ctx.fillStyle = '#E84038';
      ctx.beginPath();
      ctx.moveTo(220, ty); ctx.lineTo(228, ty); ctx.lineTo(224, ty + 5); ctx.closePath();
      ctx.fill();
    }
  }

  // ------------------------------------------------------------------ Main Loop
  let lastTs = performance.now();
  function tick(ts) {
    if (G.dead) return;
    const dt = Math.min(0.05, (ts - lastTs) / 1000);
    lastTs = ts;
    G.t += dt;

    // Consume queued rising-edge key presses cleanly ONCE per 60fps tick!
    G.frameEdges = new Set(G.pendingEdges);
    G.pendingEdges.clear();

    if (!G.boss) {
      if (justPressed('M')) audio.setMuted(!audio.muted);
      if (justPressed('R')) warpTo('pallet');
      if (G.scene === 'battle') updateBattle(dt);
      else updateOverworld(dt);
    }

    if (G.scene === 'battle') renderBattle();
    else renderOverworld();
    G.ready = true;

    requestAnimationFrame(tick);
  }

  // ------------------------------------------------------------------ Boot
  async function boot() {
    const loads = Object.entries(IMG_LIST).map(([k, url]) => new Promise((res) => {
      const im = new Image();
      im.onload = () => { IMG[k] = im; res(); };
      im.onerror = () => res();
      im.src = url;
    }));
    const [mapsRes, palRes] = await Promise.all([
      fetch('/assets/maps_meta.json').then((r) => r.json()),
      fetch('/assets/palette.json').then((r) => r.json()),
      ...loads,
    ]);
    MAPS = mapsRes;
    PAL = palRes;
    try { await document.fonts.ready; } catch (_) {}
    audio.init();
    audio.playOst('pallet', true);
    pollBridge();
    pushState();
    requestAnimationFrame(tick);
  }

  boot();
})();
