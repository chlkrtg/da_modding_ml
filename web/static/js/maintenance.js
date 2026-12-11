document.addEventListener("DOMContentLoaded", () => {
    const video = document.getElementById("daMaintVideo");
    if (!video) return;
    const rate = parseFloat(video.dataset.rate || "0.5");
    const applyRate = () => {
        video.defaultPlaybackRate = rate;
        video.playbackRate = rate;
    };
    applyRate();
    video.addEventListener("loadedmetadata", applyRate);
    video.addEventListener("play", applyRate);
});
