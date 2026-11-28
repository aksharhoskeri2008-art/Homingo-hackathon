// JANASEVA AI - Document Verification Component Script
document.addEventListener("DOMContentLoaded", () => {
    const uploadZones = document.querySelectorAll(".doc-upload-zone");
    uploadZones.forEach(zone => {
        const fileInput = zone.querySelector("input[type='file']");
        if (fileInput) {
            zone.addEventListener("click", () => fileInput.click());
            fileInput.addEventListener("change", (e) => {
                if (e.target.files && e.target.files[0]) {
                    const fileName = e.target.files[0].name;
                    const previewLabel = zone.querySelector(".upload-filename-preview");
                    if (previewLabel) {
                        previewLabel.textContent = `Selected: ${fileName}`;
                    }
                }
            });
        }
    });
});
