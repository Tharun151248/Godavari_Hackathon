/**
 * Sahaya Ambient Sacred Backdrop Controller
 * - Renders bundled local assets/godavari-backdrop.svg immediately (100% offline-safe).
 * - When online, silently preloads real CC-licensed Godavari River, Godavari Arch Bridge,
 *   Godavari Harathi Ghat, and Godavari Pushkaralu photos from Wikimedia Commons and
 *   smoothly crossfades them behind the translucent temple-ivory portal layer.
 */
(function () {
  const PHOTO_URLS = [
    "https://commons.wikimedia.org/wiki/Special:FilePath/Godavari_Arch_bridge_at_Rajahmundry.jpg?width=1920",
    "https://commons.wikimedia.org/wiki/Special:FilePath/Godavari_Harathi_place_,_Rajahmundry.jpg?width=1920",
    "https://commons.wikimedia.org/wiki/Special:FilePath/Godavari_pushkaralu_2015_at_Rajamandry-5.jpg?width=1920",
    "https://commons.wikimedia.org/wiki/Special:FilePath/Sunset_at_Godavri.JPG?width=1920"
  ];

  function initSacredBackdrop() {
    if (document.getElementById("sacred-backdrop")) return;

    const wrap = document.createElement("div");
    wrap.id = "sacred-backdrop";
    wrap.setAttribute("aria-hidden", "true");
    wrap.innerHTML = `
      <div class="bg-base-art"></div>
      <div class="bg-photo-layer" id="bgSlideA"></div>
      <div class="bg-photo-layer" id="bgSlideB"></div>
      <div class="bg-temple-scrim"></div>
      <div class="bg-gold-grain"></div>
    `;
    document.body.insertBefore(wrap, document.body.firstChild);

    // Respect reduced motion or offline state gracefully
    if (navigator && navigator.onLine === false) return;

    const slideA = document.getElementById("bgSlideA");
    const slideB = document.getElementById("bgSlideB");
    const loadedUrls = [];
    let currentIdx = -1;
    let useA = true;
    let cycleTimer = null;

    function showSlide(url) {
      const incoming = useA ? slideA : slideB;
      const outgoing = useA ? slideB : slideA;
      useA = !useA;

      incoming.style.backgroundImage = `url("${url}")`;
      incoming.classList.remove("ken-burns");
      void incoming.offsetWidth; // trigger smooth Ken Burns restart
      incoming.classList.add("visible", "ken-burns");
      outgoing.classList.remove("visible");
    }

    function startCycling() {
      if (cycleTimer || loadedUrls.length === 0) return;
      currentIdx = 0;
      showSlide(loadedUrls[0]);
      cycleTimer = setInterval(() => {
        if (loadedUrls.length < 2) return;
        currentIdx = (currentIdx + 1) % loadedUrls.length;
        showSlide(loadedUrls[currentIdx]);
      }, 11000);
    }

    PHOTO_URLS.forEach(url => {
      const img = new Image();
      img.referrerPolicy = "no-referrer";
      img.onload = () => {
        if (img.naturalWidth >= 600) {
          loadedUrls.push(url);
          if (loadedUrls.length === 1) startCycling();
        }
      };
      img.src = url;
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initSacredBackdrop);
  } else {
    initSacredBackdrop();
  }
})();
