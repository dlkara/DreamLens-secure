document.addEventListener("DOMContentLoaded", function () {
    const sidePanel = document.getElementById("sidePanel");
    const hamburgerBtn = document.getElementById("hamburgerBtn");
    const closeBtn = document.getElementById("closePanelBtn");

    if (hamburgerBtn && sidePanel) {
        hamburgerBtn.addEventListener("click", () => {
            sidePanel.classList.add("open");
            hamburgerBtn.style.display = "none";
        });
    }

    if (closeBtn && sidePanel) {
        closeBtn.addEventListener("click", () => {
            sidePanel.classList.remove("open");
            hamburgerBtn.style.display = "block";
        });
    }
});
