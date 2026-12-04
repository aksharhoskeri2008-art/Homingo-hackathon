// JANASEVA AI - Citizen Healthcare Facilities & Appointments
import { apiFetch, getSession, idempotencyKey } from '../api.js';
import { renderStatusBadge, formatDateTimeIST } from '../format.js';
import { renderErrorPanel, showLoading, hideLoading } from '../ui.js';
import { t } from '../i18n.js';

let activeTab = 'facilities';
let selectedSlotForBooking = null;
let citizenPincode = '';

document.addEventListener('DOMContentLoaded', async () => {
    const session = getSession();
    const isCitizen = Boolean(session && session.role === 'citizen' && session.citizen_id);

    if (!isCitizen) {
        renderGuestGuidance();
        setupGuestInteractions();
        return;
    }

    setupTabs(session.citizen_id);
    setupSearchForm(session.citizen_id);
    setupModalEvents(session.citizen_id);

    // Prefill pincode from citizen profile if available
    await prefillCitizenProfile(session.citizen_id);

    // Initial search
    await loadFacilities(session.citizen_id);
});

function renderGuestSignInBox(container, titleText, descText) {
    if (!container) return;
    container.innerHTML = '';

    const card = document.createElement('div');
    card.className = 'card-box p-4';

    const box = document.createElement('div');
    box.className = 'alert-banner alert-info p-3 mb-0 border rounded';

    const title = document.createElement('strong');
    title.className = 'd-block mb-1';
    title.textContent = titleText;

    const desc = document.createElement('p');
    desc.className = 'mb-3';
    desc.textContent = descText;

    const loginBtn = document.createElement('a');
    loginBtn.href = '/login?next=/healthcare';
    loginBtn.className = 'btn btn-primary btn-sm';
    loginBtn.textContent = 'Sign In as Citizen →';

    box.appendChild(title);
    box.appendChild(desc);
    box.appendChild(loginBtn);
    card.appendChild(box);
    container.appendChild(card);
}

function renderGuestGuidance() {
    const listContainer = document.getElementById('healthcareFacilitiesList');
    renderGuestSignInBox(
        listContainer,
        'Citizen Sign-In Required for Healthcare Services',
        'Sign in with your mobile number to search nearby Primary Health Centres, inspect real-time outpatient consultation slots, and book appointments.'
    );
}

function setupGuestInteractions() {
    const form = document.getElementById('facilitySearchForm');
    if (form) {
        form.addEventListener('submit', (e) => {
            e.preventDefault();
            renderGuestGuidance();
        });
    }

    const tabFacilitiesBtn = document.getElementById('tabFacilitiesBtn');
    const tabAppointmentsBtn = document.getElementById('tabAppointmentsBtn');
    const facilitiesView = document.getElementById('facilitiesView');
    const appointmentsView = document.getElementById('appointmentsView');

    if (tabFacilitiesBtn && tabAppointmentsBtn) {
        tabFacilitiesBtn.addEventListener('click', () => {
            activeTab = 'facilities';
            tabFacilitiesBtn.classList.add('active');
            tabAppointmentsBtn.classList.remove('active');
            if (facilitiesView) facilitiesView.style.display = 'block';
            if (appointmentsView) appointmentsView.style.display = 'none';
        });

        tabAppointmentsBtn.addEventListener('click', () => {
            activeTab = 'appointments';
            tabAppointmentsBtn.classList.add('active');
            tabFacilitiesBtn.classList.remove('active');
            if (facilitiesView) facilitiesView.style.display = 'none';
            if (appointmentsView) appointmentsView.style.display = 'block';
            renderGuestSignInBox(
                document.getElementById('myAppointmentsList'),
                'Citizen Sign-In Required to View Appointments',
                'Sign in with your mobile number to view, manage, or cancel your booked healthcare appointments.'
            );
        });
    }
}

async function prefillCitizenProfile(citizenId) {
    try {
        const vault = await apiFetch(`/api/v1/citizens/${citizenId}/vault`);
        if (vault && vault.citizen && vault.citizen.pincode) {
            citizenPincode = vault.citizen.pincode;
            const pincodeInput = document.getElementById('pincodeInput');
            if (pincodeInput && !pincodeInput.value) {
                pincodeInput.value = citizenPincode;
            }
        }
    } catch {
        // ignore profile lookup error silently
    }
}

function setupTabs(citizenId) {
    const tabFacilitiesBtn = document.getElementById('tabFacilitiesBtn');
    const tabAppointmentsBtn = document.getElementById('tabAppointmentsBtn');
    const facilitiesView = document.getElementById('facilitiesView');
    const appointmentsView = document.getElementById('appointmentsView');

    if (tabFacilitiesBtn && tabAppointmentsBtn) {
        tabFacilitiesBtn.addEventListener('click', () => {
            activeTab = 'facilities';
            tabFacilitiesBtn.classList.add('active');
            tabAppointmentsBtn.classList.remove('active');
            if (facilitiesView) facilitiesView.style.display = 'block';
            if (appointmentsView) appointmentsView.style.display = 'none';
        });

        tabAppointmentsBtn.addEventListener('click', () => {
            activeTab = 'appointments';
            tabAppointmentsBtn.classList.add('active');
            tabFacilitiesBtn.classList.remove('active');
            if (facilitiesView) facilitiesView.style.display = 'none';
            if (appointmentsView) appointmentsView.style.display = 'block';
            loadMyAppointments(citizenId);
        });
    }
}

function setupSearchForm(citizenId) {
    const form = document.getElementById('facilitySearchForm');
    if (!form) return;

    form.addEventListener('submit', (e) => {
        e.preventDefault();
        loadFacilities(citizenId);
    });
}

async function loadFacilities(citizenId) {
    const listContainer = document.getElementById('healthcareFacilitiesList');
    if (!listContainer) return;

    const specialtySelect = document.getElementById('specialtySelect');
    const pincodeInput = document.getElementById('pincodeInput');

    const specialty = specialtySelect ? specialtySelect.value.trim() : '';
    const pincode = pincodeInput ? pincodeInput.value.trim() : '';

    let url = '/api/v1/healthcare/facilities?limit=10';
    if (specialty) url += `&specialty=${encodeURIComponent(specialty)}`;
    if (pincode) url += `&pincode=${encodeURIComponent(pincode)}`;

    showLoading(listContainer, 'Searching healthcare facilities & available slots...');

    try {
        const facilities = await apiFetch(url);
        hideLoading(listContainer);
        listContainer.innerHTML = '';

        if (!Array.isArray(facilities) || facilities.length === 0) {
            const empty = document.createElement('div');
            empty.className = 'empty-state p-4 text-center';
            empty.textContent = 'No healthcare facilities found matching your criteria. Try searching with a different pincode or specialty.';
            listContainer.appendChild(empty);
            return;
        }

        facilities.forEach(fac => {
            renderFacilityCard(listContainer, fac, citizenId);
        });
    } catch (err) {
        renderErrorPanel(listContainer, err, () => loadFacilities(citizenId));
    }
}

function renderFacilityCard(container, fac, citizenId) {
    const card = document.createElement('div');
    card.className = 'facility-card card-box mb-3 p-3';

    // Header Row
    const headerRow = document.createElement('div');
    headerRow.className = 'd-flex justify-content-between align-items-center mb-2 flex-wrap gap-2';

    const leftTitle = document.createElement('div');
    const typeBadge = document.createElement('span');
    typeBadge.className = 'badge badge-info me-2';
    typeBadge.textContent = (fac.facility_type || 'CLINIC').toUpperCase();

    const titleH3 = document.createElement('h3');
    titleH3.className = 'd-inline m-0';
    titleH3.style.fontSize = '1.15rem';
    titleH3.textContent = fac.name;

    leftTitle.appendChild(typeBadge);
    leftTitle.appendChild(titleH3);

    headerRow.appendChild(leftTitle);

    if (typeof fac.distance_km === 'number') {
        const distBadge = document.createElement('span');
        distBadge.className = 'badge badge-secondary';
        distBadge.textContent = `${fac.distance_km.toFixed(1)} km away`;
        headerRow.appendChild(distBadge);
    }

    card.appendChild(headerRow);

    // Location / Availability Summary
    const addrP = document.createElement('p');
    addrP.className = 'text-muted mb-2';
    addrP.style.fontSize = '0.88rem';
    addrP.textContent = fac.address
        ? `📍 ${fac.address} (Pincode: ${fac.pincode})`
        : `📍 Pincode: ${fac.pincode} • ${fac.slots_available ?? 0} slots available`;
    card.appendChild(addrP);

    // Specialties pills
    if (Array.isArray(fac.specialties) && fac.specialties.length > 0) {
        const specsDiv = document.createElement('div');
        specsDiv.className = 'mb-3';
        fac.specialties.forEach(spec => {
            const pill = document.createElement('span');
            pill.className = 'badge badge-outline me-1';
            pill.style.fontSize = '0.76rem';
            pill.textContent = spec.replace(/_/g, ' ');
            specsDiv.appendChild(pill);
        });
        card.appendChild(specsDiv);
    }

    // Slots section
    const slotsSection = document.createElement('div');
    slotsSection.className = 'facility-slots-section mt-2';

    const slotsTitle = document.createElement('h4');
    slotsTitle.style.fontSize = '0.9rem';
    slotsTitle.style.fontWeight = '700';
    slotsTitle.className = 'mb-2';
    slotsTitle.textContent = 'Next Available Slots (Asia/Kolkata):';
    slotsSection.appendChild(slotsTitle);

    const slotsRow = document.createElement('div');
    slotsRow.className = 'slots-grid d-flex flex-wrap gap-2';

    const nextSlots = Array.isArray(fac.next_available_slots)
        ? fac.next_available_slots
        : (Array.isArray(fac.next_slots) ? fac.next_slots : []);

    if (nextSlots.length === 0) {
        const noSlots = document.createElement('span');
        noSlots.className = 'text-muted';
        noSlots.style.fontSize = '0.84rem';
        noSlots.textContent = 'No immediate consultation slots available online today.';
        slotsRow.appendChild(noSlots);
    } else {
        nextSlots.forEach(slot => {
            const slotBtn = document.createElement('button');
            slotBtn.type = 'button';
            slotBtn.className = 'btn btn-outline btn-sm slot-pill-btn';
            slotBtn.style.textAlign = 'left';

            const timeStr = slot.slot_time_ist || formatDateTimeIST(slot.slot_time);
            const availCount = typeof slot.available_capacity === 'number'
                ? slot.available_capacity
                : ((slot.capacity ?? 0) - (slot.booked ?? 0));

            const timeSpan = document.createElement('strong');
            timeSpan.style.display = 'block';
            timeSpan.textContent = `📅 ${timeStr}`;

            const subSmall = document.createElement('small');
            subSmall.className = 'text-muted';
            subSmall.textContent = `${slot.specialty.replace(/_/g, ' ')} • ${availCount} open`;

            slotBtn.appendChild(timeSpan);
            slotBtn.appendChild(subSmall);

            slotBtn.addEventListener('click', () => {
                openBookingModal(fac, slot);
            });

            slotsRow.appendChild(slotBtn);
        });
    }

    slotsSection.appendChild(slotsRow);
    card.appendChild(slotsSection);
    container.appendChild(card);
}

// ---------------------------------------------------------------------------
// Booking Modal & Appointment Creation
// ---------------------------------------------------------------------------

function openBookingModal(facility, slot) {
    selectedSlotForBooking = { facility, slot };

    const overlay = document.getElementById('bookingModalOverlay');
    const nameEl = document.getElementById('modalFacilityName');
    const specEl = document.getElementById('modalSpecialty');
    const timeEl = document.getElementById('modalSlotTime');
    const conflictBox = document.getElementById('modalConflictBox');
    const confirmBtn = document.getElementById('confirmBookingBtn');

    if (nameEl) nameEl.textContent = facility.name;
    if (specEl) specEl.textContent = slot.specialty.replace(/_/g, ' ');
    if (timeEl) timeEl.textContent = slot.slot_time_ist || formatDateTimeIST(slot.slot_time);

    if (conflictBox) {
        conflictBox.style.display = 'none';
        conflictBox.innerHTML = '';
    }

    if (confirmBtn) {
        confirmBtn.disabled = false;
        confirmBtn.textContent = 'Confirm Appointment';
    }

    if (overlay) overlay.style.display = 'flex';
}

function closeBookingModal() {
    const overlay = document.getElementById('bookingModalOverlay');
    if (overlay) overlay.style.display = 'none';
    selectedSlotForBooking = null;
}

function setupModalEvents(citizenId) {
    const closeBtn = document.getElementById('bookingModalCloseBtn');
    const cancelBtn = document.getElementById('bookingModalCancelBtn');
    const confirmBtn = document.getElementById('confirmBookingBtn');

    if (closeBtn) closeBtn.addEventListener('click', closeBookingModal);
    if (cancelBtn) cancelBtn.addEventListener('click', closeBookingModal);

    if (confirmBtn) {
        confirmBtn.addEventListener('click', async () => {
            if (!selectedSlotForBooking) return;
            const { facility, slot } = selectedSlotForBooking;

            confirmBtn.disabled = true;
            confirmBtn.textContent = 'Booking...';

            const conflictBox = document.getElementById('modalConflictBox');
            if (conflictBox) {
                conflictBox.style.display = 'none';
                conflictBox.innerHTML = '';
            }

            try {
                // Ensure consent for healthcare
                try {
                    await apiFetch(`/api/v1/citizens/${citizenId}/consent`, {
                        method: 'POST',
                        body: { purpose: 'healthcare' },
                    });
                } catch {
                    // ignore if consent already recorded
                }

                // POST /api/v1/healthcare/appointments
                const key = idempotencyKey();
                const appointment = await apiFetch('/api/v1/healthcare/appointments', {
                    method: 'POST',
                    idempotencyKey: key,
                    body: {
                        citizen_id: citizenId,
                        slot_id: slot.id,
                        specialty: slot.specialty,
                    },
                });

                closeBookingModal();
                showGlobalAlert(`Appointment booked successfully! Reference: ${appointment.ref_no}`, 'success');

                // Switch to appointments tab to show new appointment
                const tabAppointmentsBtn = document.getElementById('tabAppointmentsBtn');
                if (tabAppointmentsBtn) {
                    tabAppointmentsBtn.click();
                }
            } catch (err) {
                confirmBtn.disabled = false;
                confirmBtn.textContent = 'Confirm Appointment';
                handleBookingError(err, facility, slot);
            }
        });
    }
}

function handleBookingError(err, facility, slot) {
    const conflictBox = document.getElementById('modalConflictBox');
    if (!conflictBox) return;

    conflictBox.innerHTML = '';
    conflictBox.style.display = 'block';

    const errDetails = err.details || {};
    const errCode = errDetails.code || err.code || '';

    if (errCode === 'SLOT_FULL') {
        const title = document.createElement('strong');
        title.style.display = 'block';
        title.textContent = t('health.slot_full_msg');
        conflictBox.appendChild(title);

        const alts = Array.isArray(errDetails.alternatives) ? errDetails.alternatives : [];
        if (alts.length > 0) {
            const altsList = document.createElement('div');
            altsList.className = 'mt-2 d-flex flex-column gap-1';

            alts.forEach(alt => {
                const altBtn = document.createElement('button');
                altBtn.type = 'button';
                altBtn.className = 'btn btn-outline btn-sm text-start';
                altBtn.textContent = `👉 Book Alternative: ${alt.facility_name} • ${alt.slot_time_ist || formatDateTimeIST(alt.slot_time)}`;
                altBtn.addEventListener('click', () => {
                    openBookingModal({ id: alt.facility_id, name: alt.facility_name }, {
                        id: alt.slot_id,
                        specialty: slot.specialty,
                        slot_time: alt.slot_time,
                        slot_time_ist: alt.slot_time_ist,
                    });
                });
                altsList.appendChild(altBtn);
            });
            conflictBox.appendChild(altsList);
        }
        return;
    }

    if (errCode === 'DUPLICATE_APPOINTMENT') {
        const title = document.createElement('strong');
        title.style.display = 'block';
        title.textContent = t('health.duplicate_msg');

        const existingRef = errDetails.existing_ref_no || errDetails.ref_no;
        const msgP = document.createElement('p');
        msgP.className = 'mt-1 mb-2';
        msgP.textContent = `Existing Reference: ${existingRef || 'Active Booking'}`;

        const viewBtn = document.createElement('button');
        viewBtn.type = 'button';
        viewBtn.className = 'btn btn-outline btn-sm';
        viewBtn.textContent = 'View My Appointments';
        viewBtn.addEventListener('click', () => {
            closeBookingModal();
            const tabBtn = document.getElementById('tabAppointmentsBtn');
            if (tabBtn) tabBtn.click();
        });

        conflictBox.appendChild(title);
        conflictBox.appendChild(msgP);
        conflictBox.appendChild(viewBtn);
        return;
    }

    // Default error
    const defaultMsg = document.createElement('p');
    defaultMsg.className = 'm-0';
    defaultMsg.textContent = err.message || 'Unable to book appointment at this time.';
    conflictBox.appendChild(defaultMsg);
}

function showGlobalAlert(message, variant = 'info') {
    const banner = document.getElementById('healthcareAlertBanner');
    if (!banner) return;
    banner.textContent = message;
    banner.className = `alert-banner alert-${variant} mb-3 p-3`;
    banner.style.display = 'block';
    setTimeout(() => {
        banner.style.display = 'none';
    }, 6000);
}

// ---------------------------------------------------------------------------
// Tab 2: My Appointments & Cancellation (2-Hour Rule)
// ---------------------------------------------------------------------------

async function loadMyAppointments(citizenId) {
    const container = document.getElementById('myAppointmentsList');
    const badge = document.getElementById('myAppointmentsBadge');
    if (!container) return;

    showLoading(container, 'Loading your booked healthcare appointments...');

    try {
        const res = await apiFetch('/api/v1/healthcare/appointments?limit=20');
        hideLoading(container);
        container.innerHTML = '';

        const items = Array.isArray(res.items) ? res.items : [];
        if (badge) {
            badge.textContent = String(items.length);
            badge.style.display = items.length > 0 ? 'inline-block' : 'none';
        }

        if (items.length === 0) {
            const empty = document.createElement('div');
            empty.className = 'empty-state p-4 text-center';
            empty.textContent = 'You have no booked healthcare appointments yet.';
            container.appendChild(empty);
            return;
        }

        items.forEach(apt => {
            renderAppointmentCard(container, apt, citizenId);
        });
    } catch (err) {
        renderErrorPanel(container, err, () => loadMyAppointments(citizenId));
    }
}

function renderAppointmentCard(container, apt, citizenId) {
    const card = document.createElement('div');
    card.className = 'appointment-card card-box mb-3 p-3';

    // Header
    const headerRow = document.createElement('div');
    headerRow.className = 'd-flex justify-content-between align-items-center mb-2 flex-wrap gap-2';

    const refTitle = document.createElement('strong');
    refTitle.style.fontSize = '1.05rem';
    refTitle.textContent = apt.ref_no;

    const statusBadgeWrapper = document.createElement('div');
    statusBadgeWrapper.innerHTML = renderStatusBadge(apt.status);

    headerRow.appendChild(refTitle);
    headerRow.appendChild(statusBadgeWrapper);
    card.appendChild(headerRow);

    // Body
    const bodyP = document.createElement('p');
    bodyP.className = 'mb-1';
    bodyP.style.fontSize = '0.9rem';
    bodyP.textContent = `🏥 Facility: ${apt.facility_name || 'Primary Healthcare Facility'}`;
    card.appendChild(bodyP);

    const specP = document.createElement('p');
    specP.className = 'mb-1';
    specP.style.fontSize = '0.88rem';
    specP.textContent = `🩺 Specialty: ${apt.specialty ? apt.specialty.replace(/_/g, ' ') : 'General Medicine'}`;
    card.appendChild(specP);

    const timeP = document.createElement('p');
    timeP.className = 'mb-3 text-primary';
    timeP.style.fontWeight = '600';
    timeP.style.fontSize = '0.9rem';
    const timeStr = apt.slot_time_ist || formatDateTimeIST(apt.slot_time);
    timeP.textContent = `⏰ Scheduled Slot: ${timeStr} (Asia/Kolkata)`;
    card.appendChild(timeP);

    // Cancellation message alert container
    const cancelMsgBox = document.createElement('div');
    cancelMsgBox.className = 'cancel-alert-box mb-2 p-2 alert-warning';
    cancelMsgBox.style.display = 'none';
    cancelMsgBox.style.fontSize = '0.84rem';
    card.appendChild(cancelMsgBox);

    // Cancel Button for BOOKED status
    if (apt.status === 'BOOKED') {
        const cancelBtn = document.createElement('button');
        cancelBtn.type = 'button';
        cancelBtn.className = 'btn btn-outline btn-sm text-danger';
        cancelBtn.textContent = t('health.cancel_appointment');

        cancelBtn.addEventListener('click', async () => {
            if (!window.confirm(`Are you sure you want to cancel appointment ${apt.ref_no}?`)) {
                return;
            }

            cancelBtn.disabled = true;
            cancelBtn.textContent = 'Cancelling...';
            cancelMsgBox.style.display = 'none';

            try {
                await apiFetch(`/api/v1/healthcare/appointments/${encodeURIComponent(apt.ref_no)}/cancel`, {
                    method: 'POST',
                });
                cancelBtn.remove();
                statusBadgeWrapper.innerHTML = renderStatusBadge('CANCELLED');
                showGlobalAlert(`Appointment ${apt.ref_no} cancelled successfully.`, 'info');
            } catch (err) {
                cancelBtn.disabled = false;
                cancelBtn.textContent = t('health.cancel_appointment');

                cancelMsgBox.style.display = 'block';
                if (err.status === 409) {
                    cancelMsgBox.textContent = t('health.two_hour_rule');
                } else {
                    cancelMsgBox.textContent = err.message || 'Unable to cancel appointment.';
                }
            }
        });

        card.appendChild(cancelBtn);
    }

    container.appendChild(card);
}
