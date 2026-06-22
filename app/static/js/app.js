function syncScoreControls(scope) {
  scope.querySelectorAll("[data-score-range]").forEach((range) => {
    const number = range.parentElement.querySelector("[data-score-number]");
    if (!number) return;
    if (!number.value) number.value = "1.0";
    range.value = number.value;
    range.addEventListener("input", () => { number.value = range.value; });
    number.addEventListener("input", () => { range.value = number.value; });
  });
}

function setupPlaybackTracking(form) {
  const audio = document.querySelector("audio");
  if (!audio || !form) return;
  const playedInput = form.querySelector("input[name='played_seconds']");
  const maxInput = form.querySelector("input[name='max_position_seconds']");
  const elapsedInput = form.querySelector("input[name='submit_elapsed_seconds']");
  if (!playedInput || !maxInput || !elapsedInput) return;

  let startedAt = Date.now();
  let lastTick = null;
  let playedSeconds = 0;
  let maxPosition = 0;

  audio.addEventListener("play", () => { lastTick = Date.now(); });
  audio.addEventListener("pause", () => { lastTick = null; });
  audio.addEventListener("timeupdate", () => {
    const now = Date.now();
    if (!audio.paused && lastTick) {
      playedSeconds += Math.min((now - lastTick) / 1000, 1.5);
    }
    lastTick = now;
    maxPosition = Math.max(maxPosition, audio.currentTime || 0);
    playedInput.value = playedSeconds.toFixed(2);
    maxInput.value = maxPosition.toFixed(2);
    elapsedInput.value = ((now - startedAt) / 1000).toFixed(2);
  });
  form.addEventListener("submit", () => {
    elapsedInput.value = ((Date.now() - startedAt) / 1000).toFixed(2);
  });
}

function setupAdminTrackPlayer() {
  const playerPanel = document.querySelector("[data-admin-player]");
  const audio = document.querySelector("[data-admin-audio]");
  const label = document.querySelector("[data-now-playing]");
  const error = document.querySelector("[data-play-error]");
  if (!playerPanel || !audio || !label) return;

  let activeButton = null;

  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-play-url]");
    if (!button) return;

    if (activeButton) activeButton.classList.remove("is-playing");
    activeButton = button;
    activeButton.classList.add("is-playing");

    playerPanel.hidden = false;
    label.textContent = `正在加载：${button.dataset.playLabel || "音频"}`;
    if (error) {
      error.hidden = true;
      error.textContent = "";
    }

    audio.pause();
    audio.src = button.dataset.playUrl;
    audio.load();
    audio.play()
      .then(() => {
        label.textContent = `正在播放：${button.dataset.playLabel || "音频"}`;
      })
      .catch(() => {
        label.textContent = `已加载：${button.dataset.playLabel || "音频"}`;
        if (error) {
          error.hidden = false;
          error.textContent = "浏览器未能自动播放，请点击播放器上的播放按钮；如果仍不能播放，请检查音频文件是否有效。";
        }
      });
  });

  audio.addEventListener("pause", () => {
    if (activeButton) activeButton.classList.remove("is-playing");
  });

  audio.addEventListener("play", () => {
    if (activeButton) activeButton.classList.add("is-playing");
  });

  audio.addEventListener("error", () => {
    if (activeButton) activeButton.classList.remove("is-playing");
    if (!error) return;
    error.hidden = false;
    error.textContent = "音频加载失败，请确认文件存在，并且是真实可播放的 mp3/wav 文件。";
  });
}

document.addEventListener("DOMContentLoaded", () => {
  syncScoreControls(document);
  setupPlaybackTracking(document.querySelector("[data-play-tracking]"));
  setupAdminTrackPlayer();
});
