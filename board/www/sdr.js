let sdrRunning = false;
let sdrAbort = null;
let peakHold = null;
let lastTuneKey = '';

function setPreset(mhz) {
  document.getElementById('sdr-freq').value = mhz;
  peakHold = null;
  if (sdrRunning) restartStreamIfNeeded(true);
}

function restartStreamIfNeeded(force) {
  const f = document.getElementById('sdr-freq').value;
  const g = document.getElementById('sdr-gain').value;
  const r = document.getElementById('sdr-rate').value;
  const key = f + '|' + g + '|' + r;
  if (force || key !== lastTuneKey) {
    lastTuneKey = key;
    peakHold = null;
    if (sdrAbort) { try { sdrAbort.abort(); } catch (e) {} }
  }
}

function fftRadix2(re, im) {
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) {
      let tr = re[i]; re[i] = re[j]; re[j] = tr;
      let ti = im[i]; im[i] = im[j]; im[j] = ti;
    }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const ang = -2 * Math.PI / len;
    const wlenRe = Math.cos(ang), wlenIm = Math.sin(ang);
    for (let i = 0; i < n; i += len) {
      let wRe = 1, wIm = 0;
      for (let j = 0; j < len / 2; j++) {
        const uRe = re[i + j], uIm = im[i + j];
        const vRe = re[i + j + len / 2] * wRe - im[i + j + len / 2] * wIm;
        const vIm = re[i + j + len / 2] * wIm + im[i + j + len / 2] * wRe;
        re[i + j] = uRe + vRe; im[i + j] = uIm + vIm;
        re[i + j + len / 2] = uRe - vRe; im[i + j + len / 2] = uIm - vIm;
        const nxtRe = wRe * wlenRe - wIm * wlenIm;
        wIm = wRe * wlenIm + wIm * wlenRe;
        wRe = nxtRe;
      }
    }
  }
}

function heatColor(norm) {
  const v = Math.max(0, Math.min(1, norm));
  let r = 0, g = 0, b = 0;
  if (v < 0.25) { b = Math.floor(v * 4 * 180); }
  else if (v < 0.5) { g = Math.floor((v - 0.25) * 4 * 220); b = 180; }
  else if (v < 0.75) { r = Math.floor((v - 0.5) * 4 * 255); g = 220; b = Math.floor((0.75 - v) * 4 * 180); }
  else { r = 255; g = 255; b = Math.floor((v - 0.75) * 4 * 255); }
  return [r, g, b];
}

function stopSpectrum() {
  sdrRunning = false;
  if (sdrAbort) { try { sdrAbort.abort(); } catch (e) {} sdrAbort = null; }
  document.getElementById('btn-sdr-start').disabled = false;
  document.getElementById('btn-sdr-stop').disabled = true;
  document.getElementById('sdr-stat').textContent = 'Stopped';
}

async function startSpectrum() {
  stopSpectrum();
  sdrRunning = true;

  const specCvs = document.getElementById('cvs-spec');
  const wfCvs = document.getElementById('cvs-wf');
  const sCtx = specCvs.getContext('2d');
  const wCtx = wfCvs.getContext('2d');
  const W = specCvs.width, H = specCvs.height, WH = wfCvs.height;

  const fftSize = 512;
  const re = new Float32Array(fftSize);
  const im = new Float32Array(fftSize);
  const maxBins = new Float32Array(fftSize);
  const win = new Float32Array(fftSize);
  for (let i = 0; i < fftSize; i++) win[i] = 0.54 - 0.46 * Math.cos(2 * Math.PI * i / (fftSize - 1));
  peakHold = new Float32Array(W);

  document.getElementById('btn-sdr-start').disabled = true;
  document.getElementById('btn-sdr-stop').disabled = false;

  // Watch UI input changes while streaming
  const watchTimer = setInterval(() => {
    if (!sdrRunning) { clearInterval(watchTimer); return; }
    restartStreamIfNeeded(false);
  }, 250);

  while (sdrRunning) {
    const freqMhz = parseFloat(document.getElementById('sdr-freq').value) || 101.0;
    const freqHz = Math.round(freqMhz * 1e6);
    const gainTenths = parseInt(document.getElementById('sdr-gain').value, 10) || 0;
    const rate = parseInt(document.getElementById('sdr-rate').value, 10) || 1024000;
    lastTuneKey = document.getElementById('sdr-freq').value + '|' + gainTenths + '|' + rate;

    document.getElementById('sdr-stat').textContent = 'Connecting ' + freqMhz.toFixed(3) + ' MHz...';

    let fpsCount = 0, lastFpsTime = Date.now();
    let headerSkipped = 0;
    let leftover = new Uint8Array(0);

    try {
      sdrAbort = new AbortController();
      const resp = await fetch('/cgi-bin/stream.cgi?freq=' + freqHz + '&gain=' + gainTenths + '&rate=' + rate, { signal: sdrAbort.signal });
      const reader = resp.body.getReader();

      while (sdrRunning) {
        const { value, done } = await reader.read();
        if (done) break;
        let chunk = value;
        if (headerSkipped < 12) {
          const skip = Math.min(12 - headerSkipped, chunk.length);
          headerSkipped += skip;
          chunk = chunk.subarray(skip);
        }
        if (!chunk.length) continue;

        const buf = new Uint8Array(leftover.length + chunk.length);
        buf.set(leftover);
        buf.set(chunk, leftover.length);

        const blockBytes = fftSize * 2;
        const numBlocks = Math.floor(buf.length / blockBytes);
        leftover = buf.subarray(numBlocks * blockBytes);
        if (numBlocks === 0) continue;

        // Max-pool FFT across all blocks in this read so short bursts are never missed
        maxBins.fill(0);
        const step = Math.max(1, Math.floor(numBlocks / 6));
        for (let b = 0; b < numBlocks; b += step) {
          const off = b * blockBytes;
          for (let i = 0; i < fftSize; i++) {
            re[i] = ((buf[off + i * 2] - 127.5) / 127.5) * win[i];
            im[i] = ((buf[off + i * 2 + 1] - 127.5) / 127.5) * win[i];
          }
          fftRadix2(re, im);
          for (let k = 0; k < fftSize; k++) {
            const p = Math.sqrt(re[k] * re[k] + im[k] * im[k]) / fftSize;
            if (p > maxBins[k]) maxBins[k] = p;
          }
        }

        const showPeak = document.getElementById('sdr-peak').checked;

        // Scroll waterfall
        const wfImg = wCtx.getImageData(0, 0, W, WH - 1);
        wCtx.putImageData(wfImg, 0, 1);
        const lineData = wCtx.createImageData(W, 1);

        // Draw spectrum background & aligned frequency labels
        sCtx.fillStyle = '#090d16';
        sCtx.fillRect(0, 0, W, H);
        sCtx.strokeStyle = '#1e293b';
        sCtx.lineWidth = 1;
        sCtx.beginPath();
        for (let g = 1; g < 4; g++) { sCtx.moveTo(0, H * g / 4); sCtx.lineTo(W, H * g / 4); }
        for (let v = 1; v < 4; v++) { sCtx.moveTo(W * v / 4, 0); sCtx.lineTo(W * v / 4, H); }
        sCtx.stroke();

        sCtx.fillStyle = '#94a3b8';
        sCtx.font = '11px monospace';
        const spanMhz = rate / 1e6;
        sCtx.textAlign = 'left';
        sCtx.fillText((freqMhz - spanMhz / 2).toFixed(3) + ' MHz', 6, H - 6);
        sCtx.textAlign = 'center';
        sCtx.fillText(freqMhz.toFixed(3) + ' MHz', W / 2, H - 6);
        sCtx.textAlign = 'right';
        sCtx.fillText((freqMhz + spanMhz / 2).toFixed(3) + ' MHz', W - 6, H - 6);
        sCtx.textAlign = 'left';

        sCtx.strokeStyle = '#38bdf8';
        sCtx.lineWidth = 1.5;
        sCtx.beginPath();

        for (let x = 0; x < W; x++) {
          const bin = Math.floor(x * fftSize / W);
          const idx = (bin + fftSize / 2) % fftSize;
          const db = Math.max(-80, Math.min(0, 20 * Math.log10(maxBins[idx] + 1e-6)));
          const norm = (db + 80) / 80;
          if (norm > peakHold[x]) peakHold[x] = norm;
          else peakHold[x] *= 0.992;

          const y = H - norm * H;
          if (x === 0) sCtx.moveTo(x, y); else sCtx.lineTo(x, y);

          const col = heatColor(norm);
          const px = x * 4;
          lineData.data[px] = col[0];
          lineData.data[px + 1] = col[1];
          lineData.data[px + 2] = col[2];
          lineData.data[px + 3] = 255;
        }
        sCtx.stroke();

        if (showPeak) {
          sCtx.strokeStyle = 'rgba(245, 158, 11, 0.85)';
          sCtx.lineWidth = 1;
          sCtx.beginPath();
          for (let x = 0; x < W; x++) {
            const py = H - peakHold[x] * H;
            if (x === 0) sCtx.moveTo(x, py); else sCtx.lineTo(x, py);
          }
          sCtx.stroke();
        }
        wCtx.putImageData(lineData, 0, 0);

        fpsCount++;
        const now = Date.now();
        if (now - lastFpsTime >= 1000) {
          document.getElementById('sdr-stat').textContent = freqMhz.toFixed(3) + ' MHz | ' + fpsCount + ' fps (Live) | Span ' + spanMhz.toFixed(2) + ' MHz';
          fpsCount = 0;
          lastFpsTime = now;
        }
      }
    } catch (err) {
      if (err.name !== 'AbortError') {
        await new Promise(r => setTimeout(r, 250));
      }
    }
  }
}

function clickTune(ev) {
  const cvs = document.getElementById('cvs-spec');
const rect = cvs.getBoundingClientRect();
const ratio = (ev.clientX - rect.left) / rect.width - 0.5;
const rate = parseInt(document.getElementById('sdr-rate').value, 10) || 1024000;
const curMhz = parseFloat(document.getElementById('sdr-freq').value) || 101.0;
document.getElementById('sdr-freq').value = (curMhz + (ratio * rate) / 1e6).toFixed(4);
peakHold = null;
if (sdrRunning) restartStreamIfNeeded(true);
}
