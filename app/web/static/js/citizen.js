// JANASEVA AI - Citizen Portal Script
document.addEventListener("DOMContentLoaded", () => {
    // Mobile navigation toggle
    const navToggle = document.getElementById("navToggle");
    const citizenNav = document.getElementById("citizenNav");
    if (navToggle && citizenNav) {
        navToggle.addEventListener("click", () => {
            citizenNav.classList.toggle("open");
        });
    }

    // Citizen search & filter handler
    const searchInput = document.getElementById("searchInput");
    if (searchInput) {
        searchInput.addEventListener("input", (e) => {
            const query = e.target.value.toLowerCase();
            const cards = document.querySelectorAll(".filterable-card");
            let matchCount = 0;
            cards.forEach(card => {
                const text = card.textContent.toLowerCase();
                if (text.includes(query)) {
                    card.style.display = "";
                    matchCount++;
                } else {
                    card.style.display = "none";
                }
            });
            const counter = document.getElementById("resultsCount");
            if (counter) {
                counter.textContent = `Showing ${matchCount} item(s)`;
            }
        });
    }
});
