/**
 * Vivekodayam Boys Higher Secondary School — Homepage Interactions & Gallery Lightbox
 * Drop official school photographs into frontend/assets/ matching the paths below.
 */

const GALLERY_ITEMS = [
  {
    src: "./assets/hero-campus.webp",
    title: "Mahatma Gandhi Block & Campus Courtyard",
    category: "campus",
    placeholder: "Mahatma Gandhi Block",
  },
  {
    src: "./assets/about-school.webp",
    title: "Vivekananda Block",
    category: "campus",
    placeholder: "Vivekananda Block",
  },
  {
    src: "./assets/gandhi-memorial.webp",
    title: "Mahatma Gandhi Memorial (Visited 14 October 1927)",
    category: "events",
    placeholder: "Mahatma Gandhi Memorial",
  },
];

// Graceful image fallback handler: shows clean placeholder when real photo is not yet added
function attachImageFallbacks() {
  document.querySelectorAll("img[data-fallback-target]").forEach((img) => {
    const showFallback = () => {
      img.classList.add("hidden");
      const target = document.getElementById(img.dataset.fallbackTarget);
      if (target) target.classList.remove("hidden");
    };
    img.addEventListener("error", showFallback);
    if (img.complete && img.naturalWidth === 0) {
      showFallback();
    }
  });
}

// Mobile navigation drawer
function initMobileMenu() {
  const btn = document.getElementById("mobile-menu-btn");
  const drawer = document.getElementById("mobile-drawer");
  if (!btn || !drawer) return;

  btn.addEventListener("click", () => {
    const isOpen = drawer.classList.toggle("open");
    btn.setAttribute("aria-expanded", String(isOpen));
  });

  drawer.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", () => {
      drawer.classList.remove("open");
      btn.setAttribute("aria-expanded", "false");
    });
  });
}

// About Us "Read More" toggle
function initAboutToggle() {
  const btn = document.getElementById("about-read-more-btn");
  const extra = document.getElementById("about-extra");
  if (!btn || !extra) return;

  btn.addEventListener("click", () => {
    const isHidden = extra.classList.toggle("hidden");
    btn.textContent = isHidden ? "Read More" : "Read Less";
  });
}

// Photo Gallery + Category Filter + Lightbox
function initGallery() {
  const grid = document.getElementById("gallery-grid");
  const filterBtns = document.querySelectorAll(".filter-btn");
  const lightbox = document.getElementById("gallery-lightbox");
  const lbImg = document.getElementById("lightbox-img");
  const lbPlaceholder = document.getElementById("lightbox-placeholder");
  const lbCaption = document.getElementById("lightbox-caption");

  if (!grid) return;

  let activeCategory = "all";
  let filteredItems = [...GALLERY_ITEMS];
  let currentIndex = 0;

  function renderGrid() {
    filteredItems =
      activeCategory === "all"
        ? [...GALLERY_ITEMS]
        : GALLERY_ITEMS.filter((item) => item.category === activeCategory);

    grid.innerHTML = filteredItems
      .map(
        (item, idx) => `
        <article class="gallery-item" data-index="${idx}" tabindex="0" role="button" aria-label="View ${item.title}">
          <div class="photo-frame">
            <img src="${item.src}" alt="${item.title}" data-fallback-target="gal-ph-${idx}" />
            <div class="photo-placeholder hidden" id="gal-ph-${idx}">
              <strong>${item.title}</strong>
              <span>${item.placeholder}</span>
            </div>
          </div>
          <div class="gallery-caption">
            <span>${item.title}</span>
            <span style="font-size:0.75rem;color:var(--ink-400);text-transform:capitalize;">${item.category}</span>
          </div>
        </article>
      `
      )
      .join("");

    attachImageFallbacks();
  }

  function openLightbox(index) {
    currentIndex = index;
    const item = filteredItems[currentIndex];
    if (!item) return;

    lbCaption.textContent = `${item.title} (${item.category})`;
    lbImg.classList.remove("hidden");
    lbPlaceholder.classList.add("hidden");
    lbImg.onerror = () => {
      lbImg.classList.add("hidden");
      lbPlaceholder.classList.remove("hidden");
      lbPlaceholder.innerHTML = `<strong>${item.title}</strong><span>${item.placeholder}</span>`;
    };
    lbImg.src = item.src;
    lbImg.alt = item.title;
    lightbox.classList.remove("hidden");
  }

  grid.addEventListener("click", (e) => {
    const card = e.target.closest(".gallery-item");
    if (card) openLightbox(Number(card.dataset.index));
  });

  grid.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      const card = e.target.closest(".gallery-item");
      if (card) {
        e.preventDefault();
        openLightbox(Number(card.dataset.index));
      }
    }
  });

  filterBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      activeCategory = btn.dataset.category;
      filterBtns.forEach((b) => b.classList.toggle("active", b === btn));
      renderGrid();
    });
  });

  document.getElementById("lb-close")?.addEventListener("click", () => lightbox.classList.add("hidden"));
  document.getElementById("lb-prev")?.addEventListener("click", () => {
    if (!filteredItems.length) return;
    openLightbox((currentIndex - 1 + filteredItems.length) % filteredItems.length);
  });
  document.getElementById("lb-next")?.addEventListener("click", () => {
    if (!filteredItems.length) return;
    openLightbox((currentIndex + 1) % filteredItems.length);
  });

  lightbox?.addEventListener("click", (e) => {
    if (e.target === lightbox) lightbox.classList.add("hidden");
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !lightbox.classList.contains("hidden")) {
      lightbox.classList.add("hidden");
    }
  });

  renderGrid();
}

document.addEventListener("DOMContentLoaded", () => {
  attachImageFallbacks();
  initMobileMenu();
  initAboutToggle();
  initGallery();
});
