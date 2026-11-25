"""Property-style and unit tests for PII masking in app/core/pii.py."""

from __future__ import annotations


from app.core.pii import mask_pii


def test_aadhaar_masking_formats():
    # 12 digits with spaces
    assert mask_pii("My Aadhaar is 1234 5678 9012 please check") == "My Aadhaar is XXXX XXXX 9012 please check"

    # 12 digits with hyphens
    assert mask_pii("Aadhaar: 1234-5678-9012.") == "Aadhaar: XXXX-XXXX-9012."

    # 12 digits contiguous
    assert mask_pii("ID is 123456789012") == "ID is XXXXXXXX9012"

    # Multiple Aadhaar numbers
    txt = "First 9999 8888 7777 and second 1111-2222-3333"
    assert mask_pii(txt) == "First XXXX XXXX 7777 and second XXXX-XXXX-3333"


def test_indian_phone_masking_formats():
    # 10 digits starting with 6-9
    assert mask_pii("Call me at 9876543210") == "Call me at XXXXXX3210"
    assert mask_pii("Phone: 8765432109.") == "Phone: XXXXXX2109."
    assert mask_pii("Contact 7012345678 now") == "Contact XXXXXX5678 now"
    assert mask_pii("Mobile: 6123456789") == "Mobile: XXXXXX6789"

    # With +91 prefix
    assert mask_pii("WhatsApp: +91 9876543210") == "WhatsApp: +91 XXXXXX3210"
    assert mask_pii("Reach +919876543210") == "Reach +91XXXXXX3210"
    assert mask_pii("Prefix +91-9876543210") == "Prefix +91-XXXXXX3210"

    # With 0 prefix
    assert mask_pii("Dial 09876543210") == "Dial 0XXXXXX3210"


def test_pan_masking_formats():
    # Standard uppercase PAN: 5 letters, 4 digits, 1 letter
    assert mask_pii("My PAN is ABCDE1234F for tax") == "My PAN is [REDACTED_PAN] for tax"
    # Lowercase PAN
    assert mask_pii("pan: abcde1234f") == "pan: [REDACTED_PAN]"


def test_email_masking_formats():
    assert mask_pii("Send email to citizen@gov.in") == "Send email to [REDACTED_EMAIL]"
    assert mask_pii("Contact: user.name+tag@domain.co.in") == "Contact: [REDACTED_EMAIL]"


def test_non_pii_must_not_be_masked():
    # 11-digit numbers should NOT be masked as Aadhaar or Phone
    assert mask_pii("Order number 12345678901 is confirmed") == "Order number 12345678901 is confirmed"
    assert mask_pii("Track 98765432101") == "Track 98765432101"

    # 13-digit numbers should NOT be masked
    assert mask_pii("EAN 1234567890123") == "EAN 1234567890123"

    # Years like 2024, 2026
    assert mask_pii("Born in 1990 and applying in 2026") == "Born in 1990 and applying in 2026"

    # Currency amounts with commas or plain
    assert mask_pii("Income is 1,50,000 INR") == "Income is 1,50,000 INR"
    assert mask_pii("Salary of 50000 rupees") == "Salary of 50000 rupees"
    assert mask_pii("Amount 1200000") == "Amount 1200000"

    # Pincodes (6 digits)
    assert mask_pii("Bangalore pincode 560001 or 560037") == "Bangalore pincode 560001 or 560037"

    # Normal text and scheme codes
    assert mask_pii("HOUSING_SUBSIDY and POST_MATRIC_MERIT") == "HOUSING_SUBSIDY and POST_MATRIC_MERIT"


def test_property_mixed_content_pii_masking():
    # Multiple PII elements mixed in one sentence
    raw = (
        "Citizen Aarav with Aadhaar 5555 4444 3333, phone +91 9123456789, "
        "PAN ABCDE9876K and email aarav@karnataka.gov.in has income 1,20,000 in year 2026."
    )
    masked = mask_pii(raw)

    assert "5555 4444 3333" not in masked
    assert "XXXX XXXX 3333" in masked

    assert "9123456789" not in masked
    assert "+91 XXXXXX6789" in masked

    assert "ABCDE9876K" not in masked
    assert "[REDACTED_PAN]" in masked

    assert "aarav@karnataka.gov.in" not in masked
    assert "[REDACTED_EMAIL]" in masked

    # Ensure non-PII preserved
    assert "1,20,000" in masked
    assert "2026" in masked
