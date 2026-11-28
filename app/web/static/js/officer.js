// JANASEVA AI - Officer Portal Script
document.addEventListener("DOMContentLoaded", () => {
    // Sidebar toggle for mobile/responsive views
    const sidebarToggle = document.getElementById("sidebarToggle");
    const officerSidebar = document.getElementById("officerSidebar");
    if (sidebarToggle && officerSidebar) {
        sidebarToggle.addEventListener("click", () => {
            officerSidebar.classList.toggle("open");
        });
    }

    // Officer action button handlers
    const actionButtons = document.querySelectorAll("[data-officer-action]");
    actionButtons.forEach(btn => {
        btn.addEventListener("click", (e) => {
            const action = e.currentTarget.getAttribute("data-officer-action");
            const appId = e.currentTarget.getAttribute("data-app-id");
            if (confirm(`Confirm ${action.toUpperCase()} action for Application #${appId}?`)) {
                if (window.JanasevaToast) {
                    window.JanasevaToast(`Application #${appId} marked as ${action.toUpperCase()}`, "success");
                } else {
                    alert(`Application #${appId} marked as ${action.toUpperCase()}`);
                }
            }
        });
    });
});
