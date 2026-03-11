import os
import threading
from flask import Flask, render_template_string, jsonify, request, send_from_directory
from werkzeug.utils import secure_filename
from spleeter.separator import Separator

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 200 * 1024 * 1024  # 200MB max per file

MUSIC_FOLDER = 'music'
OUTPUT_FOLDER = 'output'
AUDIO_EXTENSIONS = ('.mp3', '.wav', '.flac', '.ogg', '.m4a')

os.makedirs(MUSIC_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

processing_status = {
    'running': False,
    'current': '',
    'done': [],
    'failed': [],
    'total': 0,
    'progress': 0,
    'finished': False,
    'error': '',
    'outputs': {}
}

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
  <title>AshSplit — Vocal Remover</title>
  <link href="https://fonts.googleapis.com/css2?family=Syne:wght@400;600;700;800&family=Syne+Mono&display=swap" rel="stylesheet"/>
  <style>
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
    :root {
      --bg: #070810;
      --surface: #0e0f1c;
      --card: #13142a;
      --border: #1f2040;
      --accent: #ff6b35;
      --accent2: #ffd23f;
      --blue: #4361ee;
      --green: #06d6a0;
      --text: #e8e8f5;
      --muted: #5a5a80;
      --danger: #ef233c;
    }
    body {
      background: var(--bg);
      color: var(--text);
      font-family: 'Syne', sans-serif;
      min-height: 100vh;
      overflow-x: hidden;
    }
    body::before {
      content: '';
      position: fixed;
      inset: 0;
      background-image:
        linear-gradient(rgba(255,107,53,0.02) 1px, transparent 1px),
        linear-gradient(90deg, rgba(255,107,53,0.02) 1px, transparent 1px);
      background-size: 56px 56px;
      pointer-events: none;
      z-index: 0;
    }
    .orb {
      position: fixed;
      border-radius: 50%;
      filter: blur(120px);
      pointer-events: none;
      z-index: 0;
    }
    .orb-1 { width: 500px; height: 500px; background: rgba(255,107,53,0.07); top: -200px; right: -150px; }
    .orb-2 { width: 400px; height: 400px; background: rgba(67,97,238,0.06); bottom: -100px; left: -100px; }
    .wrap {
      max-width: 820px;
      margin: 0 auto;
      padding: 56px 24px 100px;
      position: relative;
      z-index: 1;
    }
    header { margin-bottom: 52px; }
    .logo-row { display: flex; align-items: baseline; gap: 16px; flex-wrap: wrap; }
    .logo {
      font-size: clamp(48px, 9vw, 88px);
      font-weight: 800;
      letter-spacing: -2px;
      line-height: 1;
      color: var(--text);
    }
    .logo span {
      background: linear-gradient(120deg, var(--accent), var(--accent2));
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      background-clip: text;
    }
    .badge {
      background: rgba(255,107,53,0.12);
      border: 1px solid rgba(255,107,53,0.3);
      color: var(--accent);
      font-family: 'Syne Mono', monospace;
      font-size: 10px;
      letter-spacing: 2px;
      padding: 4px 10px;
      border-radius: 4px;
      text-transform: uppercase;
      align-self: center;
    }
    .sub { margin-top: 10px; color: var(--muted); font-size: 14px; font-weight: 400; }

    /* UPLOAD ZONE */
    .upload-zone {
      border: 2px dashed var(--border);
      border-radius: 20px;
      padding: 52px 32px;
      text-align: center;
      cursor: pointer;
      transition: border-color 0.25s, background 0.25s, transform 0.2s;
      background: var(--surface);
      position: relative;
      margin-bottom: 28px;
    }
    .upload-zone:hover, .upload-zone.dragover {
      border-color: var(--accent);
      background: rgba(255,107,53,0.04);
      transform: scale(1.005);
    }
    .upload-zone input[type="file"] {
      position: absolute;
      inset: 0;
      opacity: 0;
      cursor: pointer;
      width: 100%;
      height: 100%;
    }
    .upload-icon {
      width: 64px; height: 64px;
      margin: 0 auto 20px;
      background: rgba(255,107,53,0.1);
      border-radius: 16px;
      display: flex; align-items: center; justify-content: center;
      font-size: 28px;
      transition: transform 0.3s;
    }
    .upload-zone:hover .upload-icon { transform: translateY(-4px); }
    .upload-title { font-size: 18px; font-weight: 700; margin-bottom: 8px; }
    .upload-hint { color: var(--muted); font-size: 13px; line-height: 1.6; }
    .upload-hint strong { color: var(--accent); }

    /* QUEUE */
    .queue-header {
      display: flex; justify-content: space-between; align-items: center;
      margin-bottom: 14px;
    }
    .section-label {
      font-family: 'Syne Mono', monospace;
      font-size: 10px; letter-spacing: 3px;
      text-transform: uppercase; color: var(--muted);
    }
    .clear-btn {
      background: none; border: none; color: var(--muted);
      font-family: 'Syne', sans-serif; font-size: 12px;
      cursor: pointer; padding: 4px 10px; border-radius: 6px;
      transition: color 0.2s, background 0.2s;
    }
    .clear-btn:hover { color: var(--danger); background: rgba(239,35,60,0.08); }
    .queue-list { display: flex; flex-direction: column; gap: 8px; margin-bottom: 28px; }
    .queue-item {
      background: var(--card); border: 1px solid var(--border);
      border-radius: 12px; padding: 14px 18px;
      display: flex; align-items: center; gap: 14px;
      animation: slideIn 0.25s ease;
      transition: border-color 0.3s;
    }
    .queue-item.processing { border-color: var(--accent); box-shadow: 0 0 24px rgba(255,107,53,0.08); }
    .queue-item.done  { border-color: var(--green); opacity: 0.85; }
    .queue-item.failed { border-color: var(--danger); opacity: 0.8; }
    @keyframes slideIn {
      from { opacity: 0; transform: translateY(8px); }
      to   { opacity: 1; transform: translateY(0); }
    }
    .file-icon {
      width: 38px; height: 38px; border-radius: 10px;
      background: rgba(255,107,53,0.1);
      display: flex; align-items: center; justify-content: center;
      font-size: 17px; flex-shrink: 0;
    }
    .file-info { flex: 1; min-width: 0; }
    .file-name { font-size: 13px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .file-size { font-family: 'Syne Mono', monospace; font-size: 10px; color: var(--muted); margin-top: 2px; }
    .item-status { flex-shrink: 0; display: flex; align-items: center; gap: 8px; }
    .status-pill {
      font-family: 'Syne Mono', monospace; font-size: 10px;
      letter-spacing: 1px; text-transform: uppercase;
      padding: 3px 10px; border-radius: 99px;
    }
    .pill-queued      { background: rgba(90,90,128,0.2);   color: var(--muted); }
    .pill-uploading   { background: rgba(255,210,63,0.15); color: var(--accent2); }
    .pill-active      { background: rgba(255,107,53,0.15); color: var(--accent); }
    .pill-done        { background: rgba(6,214,160,0.12);  color: var(--green); }
    .pill-failed      { background: rgba(239,35,60,0.12);  color: var(--danger); }
    .remove-btn {
      background: none; border: none; color: var(--muted);
      cursor: pointer; font-size: 16px; line-height: 1;
      padding: 4px; border-radius: 4px; transition: color 0.2s; flex-shrink: 0;
    }
    .remove-btn:hover { color: var(--danger); }

    /* Wave animation */
    .wave { display: flex; align-items: center; gap: 2px; }
    .wave b {
      display: block; width: 3px; border-radius: 2px;
      background: var(--accent); animation: wv 0.7s ease-in-out infinite;
    }
    .wave b:nth-child(1) { height: 8px;  animation-delay: 0s; }
    .wave b:nth-child(2) { height: 16px; animation-delay: 0.1s; }
    .wave b:nth-child(3) { height: 10px; animation-delay: 0.2s; }
    .wave b:nth-child(4) { height: 20px; animation-delay: 0.05s; }
    .wave b:nth-child(5) { height: 6px;  animation-delay: 0.15s; }
    @keyframes wv {
      0%,100% { transform: scaleY(0.3); opacity: 0.4; }
      50%      { transform: scaleY(1);   opacity: 1; }
    }

    /* Upload progress bar */
    .up-bar { height: 2px; background: var(--border); border-radius: 99px; margin-top: 6px; overflow: hidden; display: none; }
    .up-fill { height: 100%; background: var(--accent2); width: 0%; transition: width 0.2s; }

    /* PROGRESS CARD */
    .progress-card {
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 16px; padding: 24px 28px;
      margin-bottom: 24px; display: none;
    }
    .progress-card.visible { display: block; animation: fadeUp 0.3s ease; }
    .progress-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
    .progress-label { font-size: 13px; font-weight: 600; }
    .progress-frac { font-family: 'Syne Mono', monospace; font-size: 12px; color: var(--accent); }
    .track { height: 5px; background: var(--border); border-radius: 99px; overflow: hidden; margin-bottom: 10px; }
    .fill {
      height: 100%;
      background: linear-gradient(90deg, var(--accent), var(--accent2));
      border-radius: 99px; width: 0%;
      transition: width 0.7s cubic-bezier(0.4,0,0.2,1);
    }
    .progress-current { font-family: 'Syne Mono', monospace; font-size: 11px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

    /* DOWNLOAD SECTION */
    .download-section { display: none; margin-top: 32px; animation: fadeUp 0.4s ease; }
    .download-section.visible { display: block; }
    .dl-header { display: flex; align-items: center; gap: 12px; margin-bottom: 20px; }
    .dl-title { font-size: 18px; font-weight: 700; }
    .success-badge {
      background: rgba(6,214,160,0.12); border: 1px solid rgba(6,214,160,0.3);
      color: var(--green); font-family: 'Syne Mono', monospace;
      font-size: 10px; letter-spacing: 2px; padding: 4px 10px; border-radius: 4px;
    }
    .dl-grid { display: flex; flex-direction: column; gap: 10px; }
    .dl-card {
      background: var(--card); border: 1px solid var(--border);
      border-radius: 14px; padding: 18px 20px;
    }
    .dl-song-name {
      font-size: 13px; font-weight: 700; margin-bottom: 12px;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    }
    .dl-buttons { display: flex; gap: 10px; flex-wrap: wrap; }
    .dl-btn {
      display: flex; align-items: center; gap: 8px;
      padding: 10px 18px; border-radius: 10px;
      font-family: 'Syne', sans-serif; font-size: 12px; font-weight: 600;
      text-decoration: none; transition: all 0.2s;
      border: 1px solid transparent; cursor: pointer;
    }
    .dl-btn-vocals {
      background: rgba(67,97,238,0.12); border-color: rgba(67,97,238,0.3); color: #748ffc;
    }
    .dl-btn-vocals:hover { background: rgba(67,97,238,0.22); }
    .dl-btn-instr {
      background: rgba(6,214,160,0.1); border-color: rgba(6,214,160,0.3); color: var(--green);
    }
    .dl-btn-instr:hover { background: rgba(6,214,160,0.2); }

    /* ACTIONS */
    .actions { display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 24px; }
    .btn {
      font-family: 'Syne', sans-serif; font-size: 14px; font-weight: 700;
      padding: 14px 32px; border-radius: 12px; border: none;
      cursor: pointer; transition: all 0.2s; letter-spacing: 0.3px;
      display: flex; align-items: center; gap: 8px;
    }
    .btn:active { transform: scale(0.97); }
    .btn:disabled { opacity: 0.35; cursor: not-allowed; pointer-events: none; }
    .btn-start {
      background: var(--accent); color: #fff;
      box-shadow: 0 4px 24px rgba(255,107,53,0.25);
    }
    .btn-start:hover { background: #ff7d4d; box-shadow: 0 6px 32px rgba(255,107,53,0.35); }
    .btn-ghost {
      background: transparent; color: var(--muted); border: 1px solid var(--border);
    }
    .btn-ghost:hover { color: var(--text); border-color: var(--muted); }

    @keyframes fadeUp {
      from { opacity: 0; transform: translateY(12px); }
      to   { opacity: 1; transform: translateY(0); }
    }
    @media (max-width: 580px) {
      .wrap { padding: 36px 16px 80px; }
      .logo { font-size: 48px; }
      .dl-buttons { flex-direction: column; }
      .dl-btn { justify-content: center; }
    }
  </style>
</head>
<body>
<div class="orb orb-1"></div>
<div class="orb orb-2"></div>
<div class="wrap">

  <header>
    <div class="logo-row">
      <div class="logo">Stem<span>Split</span></div>
      <div class="badge">AI Powered</div>
    </div>
    <div class="sub">Upload songs → Remove vocals → Download stems instantly</div>
  </header>

  <!-- UPLOAD ZONE -->
  <div class="upload-zone" id="uploadZone">
    <input type="file" id="fileInput" accept=".mp3,.wav,.flac,.ogg,.m4a" multiple/>
    <div class="upload-icon">🎵</div>
    <div class="upload-title">Drop your songs here</div>
    <div class="upload-hint">
      or <strong>click to browse</strong> &nbsp;·&nbsp;
      MP3, WAV, FLAC, OGG, M4A &nbsp;·&nbsp; Up to 200MB each
    </div>
  </div>

  <!-- QUEUE HEADER -->
  <div class="queue-header" id="queueHeader" style="display:none">
    <span class="section-label">Upload Queue</span>
    <button class="clear-btn" onclick="clearAll()">Clear all</button>
  </div>

  <!-- QUEUE LIST -->
  <div class="queue-list" id="queueList"></div>

  <!-- ACTIONS -->
  <div class="actions">
    <button class="btn btn-start" id="startBtn" onclick="startProcessing()" disabled>
      ▶ &nbsp;Separate All
    </button>
    <button class="btn btn-ghost" onclick="document.getElementById('fileInput').click()">
      + &nbsp;Add More
    </button>
  </div>

  <!-- PROGRESS CARD -->
  <div class="progress-card" id="progressCard">
    <div class="progress-top">
      <span class="progress-label">Separating stems...</span>
      <span class="progress-frac" id="progFrac">0 / 0</span>
    </div>
    <div class="track"><div class="fill" id="progFill"></div></div>
    <div class="progress-current" id="progCurrent">Initializing...</div>
  </div>

  <!-- DOWNLOAD SECTION -->
  <div class="download-section" id="downloadSection">
    <div class="dl-header">
      <div class="dl-title">Your Stems</div>
      <div class="success-badge">READY TO DOWNLOAD</div>
    </div>
    <div class="dl-grid" id="dlGrid"></div>
  </div>

</div>

<script>
  let queue = [];
  let pollTimer = null;
  const VALID_EXT = ['.mp3','.wav','.flac','.ogg','.m4a'];

  // Drag & Drop
  const zone = document.getElementById('uploadZone');
  zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('dragover'); });
  zone.addEventListener('dragleave', () => zone.classList.remove('dragover'));
  zone.addEventListener('drop', e => {
    e.preventDefault();
    zone.classList.remove('dragover');
    handleFiles([...e.dataTransfer.files]);
  });
  document.getElementById('fileInput').addEventListener('change', e => {
    handleFiles([...e.target.files]);
    e.target.value = '';
  });

  function handleFiles(files) {
    const valid = files.filter(f => VALID_EXT.some(ext => f.name.toLowerCase().endsWith(ext)));
    valid.forEach(f => {
      if (queue.find(q => q.name === f.name)) return;
      queue.push({ id: Math.random().toString(36).slice(2), file: f, name: f.name, size: f.size, status: 'queued' });
    });
    renderQueue();
    updateBtn();
  }

  function formatSize(b) {
    return b < 1048576 ? (b/1024).toFixed(1)+' KB' : (b/1048576).toFixed(1)+' MB';
  }

  function removeItem(id) {
    queue = queue.filter(q => q.id !== id);
    renderQueue(); updateBtn();
  }

  function clearAll() {
    queue = [];
    renderQueue(); updateBtn();
    document.getElementById('downloadSection').classList.remove('visible');
  }

  function updateBtn() {
    document.getElementById('startBtn').disabled = !queue.some(q => q.status === 'queued');
  }

  function renderQueue() {
    const list = document.getElementById('queueList');
    const header = document.getElementById('queueHeader');

    if (!queue.length) {
      list.innerHTML = '';
      header.style.display = 'none';
      return;
    }

    header.style.display = 'flex';
    list.innerHTML = queue.map(item => {
      let statusHtml = '', cardClass = '';
      if (item.status === 'uploading') {
        statusHtml = `<span class="status-pill pill-uploading">Uploading</span>`;
      } else if (item.status === 'processing') {
        statusHtml = `<div class="wave"><b></b><b></b><b></b><b></b><b></b></div><span class="status-pill pill-active">Splitting</span>`;
        cardClass = 'processing';
      } else if (item.status === 'done') {
        statusHtml = `<span class="status-pill pill-done">✓ Done</span>`;
        cardClass = 'done';
      } else if (item.status === 'failed') {
        statusHtml = `<span class="status-pill pill-failed">✗ Failed</span>`;
        cardClass = 'failed';
      } else {
        statusHtml = `<span class="status-pill pill-queued">Queued</span>`;
      }
      const canRemove = item.status === 'queued';
      return `
        <div class="queue-item ${cardClass}" id="qi-${item.id}">
          <div class="file-icon">🎵</div>
          <div class="file-info">
            <div class="file-name">${item.name}</div>
            <div class="file-size">${formatSize(item.size)}</div>
            <div class="up-bar" id="upbar-${item.id}"><div class="up-fill" id="upfill-${item.id}"></div></div>
          </div>
          <div class="item-status">${statusHtml}</div>
          ${canRemove ? `<button class="remove-btn" onclick="removeItem('${item.id}')">✕</button>` : ''}
        </div>`;
    }).join('');
  }

  async function startProcessing() {
    document.getElementById('startBtn').disabled = true;
    document.getElementById('downloadSection').classList.remove('visible');
    document.getElementById('progressCard').classList.add('visible');

    // Upload files
    for (const item of queue.filter(q => q.status === 'queued')) {
      item.status = 'uploading';
      renderQueue();

      const bar = document.getElementById('upbar-' + item.id);
      const fill = document.getElementById('upfill-' + item.id);
      if (bar) bar.style.display = 'block';

      const fd = new FormData();
      fd.append('file', item.file);

      await new Promise((resolve) => {
        const xhr = new XMLHttpRequest();
        xhr.open('POST', '/api/upload');
        xhr.upload.onprogress = e => {
          if (e.lengthComputable && fill) fill.style.width = (e.loaded/e.total*100)+'%';
        };
        xhr.onload = () => {
          item.status = xhr.status === 200 ? 'queued' : 'failed';
          if (bar) bar.style.display = 'none';
          renderQueue();
          resolve();
        };
        xhr.onerror = () => { item.status = 'failed'; renderQueue(); resolve(); };
        xhr.send(fd);
      });
    }

    // Start separation
    try {
      const res = await fetch('/api/start', { method: 'POST' });
      const data = await res.json();
      if (data.error) { alert(data.error); return; }
      pollTimer = setInterval(pollStatus, 1200);
    } catch(e) {
      alert('Failed to start: ' + e.message);
    }
  }

  async function pollStatus() {
    try {
      const res = await fetch('/api/status');
      const data = await res.json();

      queue.forEach(item => {
        if (data.done.includes(item.name))        item.status = 'done';
        else if (data.failed.includes(item.name)) item.status = 'failed';
        else if (data.current === item.name)      item.status = 'processing';
      });
      renderQueue();

      const pct = data.total > 0 ? (data.progress / data.total * 100) : 0;
      document.getElementById('progFill').style.width = pct + '%';
      document.getElementById('progFrac').textContent = `${data.progress} / ${data.total}`;
      document.getElementById('progCurrent').textContent =
        data.current ? `Now splitting: ${data.current}` : 'Processing...';

      if (data.finished) {
        clearInterval(pollTimer);
        document.getElementById('progressCard').classList.remove('visible');
        updateBtn();
        showDownloads(data.outputs);
      }
    } catch(e) { console.error(e); }
  }

  function showDownloads(outputs) {
    const grid = document.getElementById('dlGrid');
    const entries = Object.entries(outputs);
    if (!entries.length) return;
    grid.innerHTML = entries.map(([songName]) => {
      const base = songName.replace(/\.[^/.]+$/, '');
      return `
        <div class="dl-card">
          <div class="dl-song-name">🎵 ${songName}</div>
          <div class="dl-buttons">
            <a class="dl-btn dl-btn-vocals"
               href="/api/download/${encodeURIComponent(base)}/vocals"
               download="${base}_vocals.wav">
              🎤 &nbsp;Vocals Only
            </a>
            <a class="dl-btn dl-btn-instr"
               href="/api/download/${encodeURIComponent(base)}/accompaniment"
               download="${base}_instrumental.wav">
              🎸 &nbsp;Instrumental
            </a>
          </div>
        </div>`;
    }).join('');
    document.getElementById('downloadSection').classList.add('visible');
    document.getElementById('downloadSection').scrollIntoView({ behavior: 'smooth' });
  }
</script>
</body>
</html>"""


def run_separation(song_names):
    global processing_status
    try:
        separator = Separator('spleeter:2stems')
        processing_status.update({
            'running': True, 'current': '', 'done': [], 'failed': [],
            'total': len(song_names), 'progress': 0,
            'finished': False, 'error': '', 'outputs': {}
        })

        for song in song_names:
            processing_status['current'] = song
            try:
                song_path = os.path.join(MUSIC_FOLDER, song)
                separator.separate_to_file(song_path, OUTPUT_FOLDER)
                processing_status['done'].append(song)
                base = os.path.splitext(song)[0]
                processing_status['outputs'][song] = {
                    'vocals': f'/api/download/{base}/vocals',
                    'accompaniment': f'/api/download/{base}/accompaniment'
                }
            except Exception as e:
                processing_status['failed'].append(song)
                print(f"Failed: {song} — {e}")
            processing_status['progress'] += 1

        processing_status['current'] = ''
        processing_status['finished'] = True
        processing_status['running'] = False

    except Exception as e:
        processing_status['finished'] = True
        processing_status['running'] = False
        processing_status['error'] = str(e)


@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)


@app.route('/api/upload', methods=['POST'])
def api_upload():
    if 'file' not in request.files:
        return jsonify({'error': 'No file'}), 400
    f = request.files['file']
    if not f.filename:
        return jsonify({'error': 'Empty filename'}), 400
    filename = secure_filename(f.filename)
    if not filename.lower().endswith(AUDIO_EXTENSIONS):
        return jsonify({'error': 'Invalid file type'}), 400
    f.save(os.path.join(MUSIC_FOLDER, filename))
    return jsonify({'ok': True, 'filename': filename})


@app.route('/api/start', methods=['POST'])
def api_start():
    if processing_status['running']:
        return jsonify({'error': 'Already running'}), 400
    songs = [f for f in os.listdir(MUSIC_FOLDER) if f.lower().endswith(AUDIO_EXTENSIONS)]
    if not songs:
        return jsonify({'error': 'No songs uploaded yet'}), 400
    thread = threading.Thread(target=run_separation, args=(songs,), daemon=True)
    thread.start()
    return jsonify({'status': 'started', 'total': len(songs)})


@app.route('/api/status')
def api_status():
    return jsonify(processing_status)


@app.route('/api/download/<song_base>/<stem>')
def api_download(song_base, stem):
    folder = os.path.join(OUTPUT_FOLDER, song_base)
    return send_from_directory(folder, f'{stem}.wav', as_attachment=True)


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)