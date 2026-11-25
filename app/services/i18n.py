"""Internationalization (i18n) catalog and formatting service.

Supported full languages: en, hi, kn.
Languages ta and te fall back to English for now.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

CATALOG: dict[str, dict[str, str]] = {
    "voice.stt_failed": {
        "en": "Sorry, I didn't catch that, could you say it again?",
        "hi": "क्षमा करें, मैं समझ नहीं पाया, क्या आप इसे फिर से कह सकते हैं?",
        "kn": "ಕ್ಷಮಿಸಿ, ನನಗೆ ಸರಿಯಾಗಿ ಕೇಳಿಸಲಿಲ್ಲ, ದಯವಿಟ್ಟು ಮತ್ತೊಮ್ಮೆ ಹೇಳಬಹುದೇ?",
    },
    "common.next_step_prefix": {
        "en": "Next step:",
        "hi": "अगला कदम:",
        "kn": "ಮುಂದಿನ ಹಂತ:",
    },
    "assist.greeting": {
        "en": "Hello! I am your GovAI digital assistant. I can help you explore government schemes, check your eligibility using your vault, and submit applications.",
        "hi": "नमस्ते! मैं आपका GovAI सरकारी डिजिटल सहायक हूँ। मैं योजनाओं को खोजने, आपकी पात्रता जांचने और आवेदन करने में मदद कर सकता हूँ।",
        "kn": "ನಮಸ್ಕಾರ! ನಾನು ನಿಮ್ಮ GovAI ಡಿಜಿಟಲ್ ಸಹಾಯಕ. ಸರಕಾರಿ ಯೋಜನೆಗಳನ್ನು ಅನ್ವೇಷಿಸಲು, ನಿಮ್ಮ ವಾಲ್ಟ್ ಬಳಸಿ ಅರ್ಹತೆಯನ್ನು ಪರಿಶೀಲಿಸಲು ಮತ್ತು ಅರ್ಜಿ ಸಲ್ಲಿಸಲು ನಾನು ನಿಮಗೆ ಸಹಾಯ ಮಾಡುತ್ತೇನೆ.",
    },
    "assist.greeting_next_step": {
        "en": "Ask me to list available schemes or check your eligibility for a scheme.",
        "hi": "योजनाओं की सूची देखने के लिए 'योजनाएं दिखाएं' कहें या किसी योजना की पात्रता पूछें।",
        "kn": "ಲಭ್ಯವಿರುವ ಯೋಜನೆಗಳ ಪಟ್ಟಿಯನ್ನು ಕೇಳಿ ಅಥವಾ ಯೋಜನೆಯ ಅರ್ಹತೆಯನ್ನು ಪರಿಶೀಲಿಸಲು ಕೇಳಿ.",
    },
    "assist.schemes_list": {
        "en": "Here are the government schemes available: {schemes}.",
        "hi": "यहाँ उपलब्ध सरकारी योजनाएं हैं: {schemes}।",
        "kn": "ಲಭ್ಯವಿರುವ ಸರಕಾರಿ ಯೋಜನೆಗಳು ಇಲ್ಲಿವೆ: {schemes}.",
    },
    "assist.schemes_list_next_step": {
        "en": "Ask 'Am I eligible for {first_scheme}?' or pick any scheme to check.",
        "hi": "पात्रता जांचने के लिए पूछें 'क्या मैं {first_scheme} के लिए पात्र हूँ?' या किसी भी योजना को चुनें।",
        "kn": "'ನಾನು {first_scheme} ಯೋಜನೆಗೆ ಅರ್ಹನೇ?' ಎಂದು ಕೇಳಿ ಅಥವಾ ಪರಿಶೀಲಿಸಲು ಯಾವುದೇ ಯೋಜನೆಯನ್ನು ಆಯ್ಕೆಮಾಡಿ.",
    },
    "assist.vault_summary": {
        "en": "Your GovAI Vault contains verified profile records: {details}.",
        "hi": "आपके GovAI वॉल्ट में सत्यापित प्रोफ़ाइल रिकॉर्ड हैं: {details}।",
        "kn": "ನಿಮ್ಮ GovAI ವಾಲ್ಟ್ ಪರಿಶೀಲಿಸಿದ ಪ್ರೊಫೈಲ್ ದಾಖಲೆಗಳನ್ನು ಒಳಗೊಂಡಿದೆ: {details}.",
    },
    "assist.vault_empty": {
        "en": "Your GovAI Vault does not have any verified documents yet.",
        "hi": "आपके GovAI वॉल्ट में अभी तक कोई सत्यापित दस्तावेज़ नहीं हैं।",
        "kn": "ನಿಮ್ಮ GovAI ವಾಲ್ಟ್‌ನಲ್ಲಿ ಇನ್ನೂ ಯಾವುದೇ ಪರಿಶೀಲಿಸಿದ ದಾಖಲೆಗಳಿಲ್ಲ.",
    },
    "assist.vault_next_step": {
        "en": "Upload required documents or check schemes you might be eligible for.",
        "hi": "आवश्यक दस्तावेज़ अपलोड करें या उन योजनाओं की जाँच करें जिनके लिए आप पात्र हो सकते हैं।",
        "kn": "ಅಗತ್ಯ ದಾಖಲೆಗಳನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ ಅಥವಾ ನೀವು ಅರ್ಹರಾಗಿರುವ ಯೋಜನೆಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.",
    },
    "assist.eligibility_auto_approved": {
        "en": "Good news! Based on your verified vault documents, you meet all eligibility criteria for {scheme_name}.",
        "hi": "शुभ समाचार! आपके सत्यापित वॉल्ट दस्तावेज़ों के आधार पर, आप {scheme_name} के लिए सभी पात्रता मानदंडों को पूरा करते हैं।",
        "kn": "ಶುಭ ಸುದ್ದಿ! ನಿಮ್ಮ ಪರಿಶೀಲಿಸಿದ ವಾಲ್ಟ್ ದಾಖಲೆಗಳ ಆಧಾರದ ಮೇಲೆ, ನೀವು {scheme_name} ಯೋಜನೆಗೆ ಎಲ್ಲಾ ಅರ್ಹತಾ ಮಾನದಂಡಗಳನ್ನು ಪೂರೈಸುತ್ತೀರಿ.",
    },
    "assist.eligibility_auto_approved_next_step": {
        "en": "Would you like me to submit your application for {scheme_name}? Reply YES to confirm.",
        "hi": "क्या आप चाहते हैं कि मैं {scheme_name} के लिए आपका आवेदन जमा करूँ? पुष्टि के लिए हाँ कहें।",
        "kn": "ನಾನು {scheme_name} ಗಾಗಿ ನಿಮ್ಮ ಅರ್ಜಿಯನ್ನು ಸಲ್ಲಿಸಬೇಕೇ? ದೃಢೀಕರಿಸಲು ಹೌದು ಎಂದು ಉತ್ತರಿಸಿ.",
    },
    "assist.eligibility_officer_review_failed": {
        "en": "You do not meet all automated criteria for {scheme_name}:\n{failed_details}\nHowever, an officer can still review your application and evaluate special exceptions.",
        "hi": "आप {scheme_name} के लिए स्वचालित मानदंडों को पूरा नहीं करते हैं:\n{failed_details}\nहालाँकि, एक अधिकारी अभी भी आपके आवेदन की समीक्षा कर सकता है और विशेष छूट का मूल्यांकन कर सकता है।",
        "kn": "ನೀವು {scheme_name} ಗಾಗಿ ಎಲ್ಲಾ ಸ್ವಯಂಚಾಲಿತ ಮಾನದಂಡಗಳನ್ನು ಪೂರೈಸುವುದಿಲ್ಲ:\n{failed_details}\nಆದಾಗ್ಯೂ, ಒಬ್ಬ ಅಧಿಕಾರಿಯು ನಿಮ್ಮ ಅರ್ಜಿಯನ್ನು ಪರಿಶೀಲಿಸಿ ವಿಶೇಷ ವಿನಾಯಿತಿಗಳನ್ನು ಪರಿಗಣಿಸಬಹುದು.",
    },
    "assist.eligibility_officer_review_failed_next_step": {
        "en": "Would you like to submit this application for officer review? Reply YES to proceed.",
        "hi": "क्या आप अधिकारी समीक्षा के लिए यह आवेदन जमा करना चाहते हैं? आगे बढ़ने के लिए हाँ कहें।",
        "kn": "ನೀವು ಅಧಿಕಾರಿ ಪರಿಶೀಲನೆಗಾಗಿ ಈ ಅರ್ಜಿಯನ್ನು ಸಲ್ಲಿಸಲು ಬಯಸುವಿರಾ? ಮುಂದುವರಿಯಲು ಹೌದು ಎಂದು ಉತ್ತರಿಸಿ.",
    },
    "assist.eligibility_officer_review_expired": {
        "en": "Your document ({expired_docs}) appears to be expired. An officer will need to review it, or you can re-upload a valid document.",
        "hi": "आपका दस्तावेज़ ({expired_docs}) समाप्त हो चुका प्रतीत होता है। एक अधिकारी को इसकी समीक्षा करनी होगी, या आप एक वैध दस्तावेज़ पुनः अपलोड कर सकते हैं।",
        "kn": "ನಿಮ್ಮ ದಾಖಲೆ ({expired_docs}) ಅವಧಿ ಮೀರಿದಂತೆ ಕಾಣುತ್ತಿದೆ. ಒಬ್ಬ ಅಧಿಕಾರಿ ಇದನ್ನು ಪರಿಶೀಲಿಸಬೇಕಾಗುತ್ತದೆ, ಅಥವಾ ನೀವು ಮಾನ್ಯ ದಾಖಲೆಯನ್ನು ಮರು-ಅಪ್‌ಲೋಡ್ ಮಾಡಬಹುದು.",
    },
    "assist.eligibility_officer_review_expired_next_step": {
        "en": "Re-upload a valid {first_expired_doc} or reply YES to submit for officer review.",
        "hi": "एक वैध {first_expired_doc} पुनः अपलोड करें या अधिकारी समीक्षा के लिए जमा करने हेतु हाँ कहें।",
        "kn": "ಮಾನ್ಯ {first_expired_doc} ಅನ್ನು ಮರು-ಅಪ್‌ಲೋಡ್ ಮಾಡಿ ಅಥವಾ ಅಧಿಕಾರಿ ಪರಿಶೀಲನೆಗೆ ಸಲ್ಲಿಸಲು ಹೌದು ಎಂದು ಉತ್ತರಿಸಿ.",
    },
    "assist.eligibility_officer_review_low_conf": {
        "en": "Your document ({low_conf_docs}) has low extraction confidence (<0.90) and requires manual officer review.",
        "hi": "आपके दस्तावेज़ ({low_conf_docs}) का निष्कर्षण विश्वास कम है (<0.90) और इसके लिए मैन्युअल अधिकारी समीक्षा की आवश्यकता है।",
        "kn": "ನಿಮ್ಮ ದಾಖಲೆಯು ({low_conf_docs}) ಕಡಿಮೆ ವಿಶ್ವಾಸಾರ್ಹತೆ ಹೊಂದಿದೆ ಮತ್ತು ಅಧಿಕಾರಿಯ ಪರಿಶೀಲನೆ ಅಗತ್ಯವಿದೆ.",
    },
    "assist.eligibility_officer_review_low_conf_next_step": {
        "en": "Reply YES to proceed with officer review, or re-upload a clearer image.",
        "hi": "अधिकारी समीक्षा के साथ आगे बढ़ने के लिए हाँ कहें, या एक स्पष्ट छवि पुनः अपलोड करें।",
        "kn": "ಅಧಿಕಾರಿ ಪರಿಶೀಲನೆಯೊಂದಿಗೆ ಮುಂದುವರಿಯಲು ಹೌದು ಎಂದು ಉತ್ತರಿಸಿ, ಅಥವಾ ಸ್ಪಷ್ಟವಾದ ಚಿತ್ರವನ್ನು ಮರು-ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.",
    },
    "assist.eligibility_officer_review_generic": {
        "en": "Your application for {scheme_name} requires officer review. Explanation: {explanation}.",
        "hi": "{scheme_name} के लिए आपके आवेदन की अधिकारी समीक्षा आवश्यक है। स्पष्टीकरण: {explanation}।",
        "kn": "{scheme_name} ಗಾಗಿ ನಿಮ್ಮ ಅರ್ಜಿಗೆ ಅಧಿಕಾರಿಯ ಪರಿಶೀಲನೆ ಅಗತ್ಯವಿದೆ. ವಿವರಣೆ: {explanation}.",
    },
    "assist.eligibility_officer_review_generic_next_step": {
        "en": "Would you like to submit your application for officer review? Reply YES to confirm.",
        "hi": "क्या आप अधिकारी समीक्षा के लिए अपना आवेदन जमा करना चाहते हैं? पुष्टि के लिए हाँ कहें।",
        "kn": "ನೀವು ಅಧಿಕಾರಿ ಪರಿಶೀಲನೆಗಾಗಿ ನಿಮ್ಮ ಅರ್ಜಿಯನ್ನು ಸಲ್ಲಿಸಲು ಬಯಸುವಿರಾ? ದೃಢೀಕರಿಸಲು ಹೌದು ಎಂದು ಉತ್ತರಿಸಿ.",
    },
    "assist.eligibility_missing_docs": {
        "en": "To apply for {scheme_name}, you need the following documents in your vault: {missing_docs}.",
        "hi": "{scheme_name} के लिए आवेदन करने हेतु आपके वॉल्ट में निम्नलिखित दस्तावेज़ होने चाहिए: {missing_docs}।",
        "kn": "{scheme_name} ಯೋಜನೆಗೆ ಅರ್ಜಿ ಸಲ್ಲಿಸಲು, ನಿಮ್ಮ ವಾಲ್ಟ್‌ನಲ್ಲಿ ಈ ಕೆಳಗಿನ ದಾಖಲೆಗಳು ಬೇಕಾಗುತ್ತವೆ: {missing_docs}.",
    },
    "assist.eligibility_missing_docs_next_step": {
        "en": "Please upload the missing documents to your vault before applying.",
        "hi": "कृपया आवेदन करने से पहले छूटे हुए दस्तावेज़ अपने वॉल्ट में अपलोड करें।",
        "kn": "ಅರ್ಜಿ ಸಲ್ಲಿಸುವ ಮುನ್ನ ದಯವಿಟ್ಟು ಬಾಕಿ ಇರುವ ದಾಖಲೆಗಳನ್ನು ನಿಮ್ಮ ವಾಲ್ಟ್‌ಗೆ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.",
    },
    "assist.confirm_prompt": {
        "en": "Would you like me to submit your application for {scheme_name}? Please reply YES to confirm or NO to cancel.",
        "hi": "क्या आप चाहते हैं कि मैं {scheme_name} के लिए आपका आवेदन जमा करूँ? पुष्टि करने के लिए हाँ (YES) या रद्द करने के लिए नहीं (NO) कहें।",
        "kn": "ನಾನು {scheme_name} ಗಾಗಿ ನಿಮ್ಮ ಅರ್ಜಿಯನ್ನು ಸಲ್ಲಿಸಬೇಕೇ? ದೃಢೀಕರಿಸಲು ಹೌದು (YES) ಅಥವಾ ರದ್ದುಗೊಳಿಸಲು ಇಲ್ಲ (NO) ಎಂದು ಉತ್ತರಿಸಿ.",
    },
    "assist.confirm_prompt_next_step": {
        "en": "Reply YES to submit or NO to cancel.",
        "hi": "जमा करने के लिए हाँ कहें या रद्द करने के लिए नहीं कहें।",
        "kn": "ಸಲ್ಲಿಸಲು ಹೌದು ಎನ್ನಿ ಅಥವಾ ರದ್ದುಗೊಳಿಸಲು ಇಲ್ಲ ಎನ್ನಿ.",
    },
    "assist.submitted": {
        "en": "Your application for {scheme_name} has been successfully submitted! Your application reference number is {ref_no}.",
        "hi": "{scheme_name} के लिए आपका आवेदन सफलतापूर्वक जमा कर दिया गया है! आपकी संदर्भ संख्या है: {ref_no}।",
        "kn": "{scheme_name} ಯೋಜನೆಗಾಗಿ ನಿಮ್ಮ ಅರ್ಜಿಯನ್ನು ಯಶಸ್ವಿಯಾಗಿ ಸಲ್ಲಿಸಲಾಗಿದೆ! ನಿಮ್ಮ ಅರ್ಜಿ ಉಲ್ಲೇಖ ಸಂಖ್ಯೆ {ref_no}.",
    },
    "assist.submitted_next_step": {
        "en": "You can track your application status anytime using reference number {ref_no}.",
        "hi": "आप संदर्भ संख्या {ref_no} का उपयोग करके कभी भी अपने आवेदन की स्थिति की जांच कर सकते हैं।",
        "kn": "{ref_no} ಉಲ್ಲೇಖ ಸಂಖ್ಯೆಯನ್ನು ಬಳಸಿಕೊಂಡು ನೀವು ಯಾವಾಗ ಬೇಕಾದರೂ ನಿಮ್ಮ ಅರ್ಜಿಯ ಸ್ಥಿತಿಯನ್ನು ಟ್ರ್ಯಾಕ್ ಮಾಡಬಹುದು.",
    },
    "assist.cancelled": {
        "en": "Application submission for {scheme_name} has been cancelled.",
        "hi": "{scheme_name} के लिए आवेदन जमा करना रद्द कर दिया गया है।",
        "kn": "{scheme_name} ಗಾಗಿ ಅರ್ಜಿ ಸಲ್ಲಿಕೆಯನ್ನು ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ.",
    },
    "assist.cancelled_next_step": {
        "en": "Let me know if you would like to explore other schemes or check your vault.",
        "hi": "यदि आप अन्य योजनाओं को देखना चाहते हैं या अपने वॉल्ट की जांच करना चाहते हैं तो मुझे बताएं।",
        "kn": "ನೀವು ಇತರ ಯೋಜನೆಗಳನ್ನು ನೋಡಲು ಅಥವಾ ನಿಮ್ಮ ವಾಲ್ಟ್ ಪರಿಶೀಲಿಸಲು ಬಯಸಿದರೆ ನನಗೆ ತಿಳಿಸಿ.",
    },
    "assist.ambiguous_confirmation": {
        "en": "I didn't quite catch your decision. Would you like to submit your application for {scheme_name}?",
        "hi": "मैं आपका निर्णय ठीक से समझ नहीं पाया। क्या आप {scheme_name} के लिए अपना आवेदन जमा करना चाहते हैं?",
        "kn": "ನಿಮ್ಮ ನಿರ್ಧಾರ ನನಗೆ ಸ್ಪಷ್ಟವಾಗಿ ಅರ್ಥವಾಗಲಿಲ್ಲ. ನೀವು {scheme_name} ಗಾಗಿ ಅರ್ಜಿ ಸಲ್ಲಿಸಲು ಬಯಸುವಿರಾ?",
    },
    "assist.ambiguous_confirmation_next_step": {
        "en": "Please reply YES to submit or NO to cancel.",
        "hi": "कृपया जमा करने के लिए हाँ कहें या रद्द करने के लिए नहीं कहें।",
        "kn": "ದಯವಿಟ್ಟು ಸಲ್ಲಿಸಲು ಹೌದು ಅಥವಾ ರದ್ದುಗೊಳಿಸಲು ಇಲ್ಲ ಎಂದು ಉತ್ತರಿಸಿ.",
    },
    "assist.specify_scheme": {
        "en": "Which government scheme would you like to check eligibility for?",
        "hi": "आप किस सरकारी योजना के लिए पात्रता की जांच करना चाहते हैं?",
        "kn": "ನೀವು ಯಾವ ಸರಕಾರಿ ಯೋಜನೆಗಾಗಿ ಅರ್ಹತೆ ಪರಿಶೀಲಿಸಲು ಬಯಸುತ್ತೀರಿ?",
    },
    "assist.specify_scheme_next_step": {
        "en": "Say 'List schemes' or name a specific scheme like PENSION_SENIOR or RATION_BPL.",
        "hi": "'योजनाएं दिखाएं' कहें या किसी विशिष्ट योजना का नाम बताएं जैसे PENSION_SENIOR या RATION_BPL।",
        "kn": "'ಯೋಜನೆಗಳ ಪಟ್ಟಿ' ಎನ್ನಿ ಅಥವಾ PENSION_SENIOR ಅಥವಾ RATION_BPL ನಂತಹ ನಿರ್ದಿಷ್ಟ ಯೋಜನೆಯ ಹೆಸರನ್ನು ತಿಳಿಸಿ.",
    },
    "assist.not_eligible": {
        "en": "You do not meet the criteria for {scheme_name}. Reason: {reason}.",
        "hi": "आप {scheme_name} के मानदंडों को पूरा नहीं करते हैं। कारण: {reason}।",
        "kn": "ನೀವು {scheme_name} ಯೋಜನೆಯ ಮಾನದಂಡಗಳನ್ನು ಪೂರೈಸುವುದಿಲ್ಲ. ಕಾರಣ: {reason}.",
    },
    "assist.not_eligible_next_step": {
        "en": "You can explore other available schemes.",
        "hi": "आप अन्य उपलब्ध योजनाओं को देख सकते हैं।",
        "kn": "ನೀವು ಲಭ್ಯವಿರುವ ಇತರ ಯೋಜನೆಗಳನ್ನು ಅನ್ವೇಷಿಸಬಹುದು.",
    },
    "assist.default_next_step": {
        "en": "Tell me how I can assist you further.",
        "hi": "बताएं कि मैं आपकी और कैसे सहायता कर सकता हूँ।",
        "kn": "ನಾನು ನಿಮಗೆ ಮತ್ತಷ್ಟು ಹೇಗೆ ಸಹಾಯ ಮಾಡಬಹುದು ಎಂದು ತಿಳಿಸಿ.",
    },
    "voice.doc_verified_eligible": {
        "en": "Got your {doc_name}, you are now eligible for {scheme_name}. Shall I submit?",
        "hi": "आपका {doc_name} मिल गया है, अब आप {scheme_name} के लिए पात्र हैं। क्या मैं आवेदन जमा करूँ?",
        "kn": "ನಿಮ್ಮ {doc_name} ದೊರೆತಿದೆ, ನೀವು ಈಗ {scheme_name} ಯೋಜನೆಗೆ ಅರ್ಹರಾಗಿದ್ದೀರಿ. ನಾನು ಅರ್ಜಿಯನ್ನು ಸಲ್ಲಿಸಬೇಕೇ?",
    },
    "voice.doc_verified_missing": {
        "en": "Got your {doc_name}, verified successfully. However, you still need to submit: {missing_docs}.",
        "hi": "आपका {doc_name} सफलतापूर्वक सत्यापित हो गया। हालाँकि, आपको अभी भी ये दस्तावेज़ जमा करने होंगे: {missing_docs}।",
        "kn": "ನಿಮ್ಮ {doc_name} ಯಶಸ್ವಿಯಾಗಿ ಪರಿಶೀಲಿಸಲ್ಪಟ್ಟಿದೆ. ಆದರೆ, ನೀವು ಇನ್ನೂ ಈ ದಾಖಲೆಗಳನ್ನು ಸಲ್ಲಿಸಬೇಕಾಗಿದೆ: {missing_docs}.",
    },
    "voice.doc_needs_review": {
        "en": "Your {doc_name} was received, but needs officer verification before we can proceed.",
        "hi": "आपका {doc_name} प्राप्त हो गया है, लेकिन आगे बढ़ने से पहले अधिकारी सत्यापन की आवश्यकता है।",
        "kn": "ನಿಮ್ಮ {doc_name} ಸ್ವೀಕರಿಸಲಾಗಿದೆ, ಆದರೆ ಮುಂದುವರಿಯುವ ಮೊದಲು ಅಧಿಕಾರಿಯ ಪರಿಶೀಲನೆ ಅಗತ್ಯವಿದೆ.",
    },
    "voice.doc_verified_general": {
        "en": "Got your {doc_name}, verified successfully and added to your vault.",
        "hi": "आपका {doc_name} सफलतापूर्वक सत्यापित हो गया और आपके वॉल्ट में जोड़ दिया गया।",
        "kn": "ನಿಮ್ಮ {doc_name} ಯಶಸ್ವಿಯಾಗಿ ಪರಿಶೀಲಿಸಲ್ಪಟ್ಟಿದೆ ಮತ್ತು ನಿಮ್ಮ ವಾಲ್ಟ್‌ಗೆ ಸೇರಿಸಲಾಗಿದೆ.",
    },
    "shop.prompt_shop_name": {
        "en": "Please enter your shop or business name (2 to 80 characters).",
        "hi": "कृपया अपनी दुकान या व्यवसाय का नाम दर्ज करें (2 से 80 अक्षर)।",
        "kn": "ದಯವಿಟ್ಟು ನಿಮ್ಮ ಅಂಗಡಿ ಅಥವಾ ವ್ಯವಹಾರದ ಹೆಸರನ್ನು ನಮೂದಿಸಿ (2 ರಿಂದ 80 ಅಕ್ಷರಗಳು).",
    },
    "shop.prompt_employee_count": {
        "en": "How many employees work at your shop? (0 to 500)",
        "hi": "आपकी दुकान में कितने कर्मचारी काम करते हैं? (0 से 500)",
        "kn": "ನಿಮ್ಮ ಅಂಗಡಿಯಲ್ಲಿ ಎಷ್ಟು ಉದ್ಯೋಗಿಗಳು ಕೆಲಸ ಮಾಡುತ್ತಾರೆ? (0 ರಿಂದ 500)",
    },
    "shop.prompt_commercial_zone": {
        "en": "Is your shop located in a designated commercial zone? (yes/no)",
        "hi": "क्या आपकी दुकान वाणिज्यिक क्षेत्र (commercial zone) में स्थित है? (हाँ/नहीं)",
        "kn": "ನಿಮ್ಮ ಅಂಗಡಿಯು ಗೊತ್ತುಪಡಿಸಿದ ವಾಣಿಜ್ಯ ವಲಯದಲ್ಲಿದೆಯೇ (commercial zone)? (ಹೌದು/ಇಲ್ಲ)",
    },
}


def t(key: str, lang: str | None = "en", **params: Any) -> str:
    """Translate a message key into the requested language with parameters.

    Safe fallback to English when language is unsupported or translation is missing.
    Raises KeyError if the translation key does not exist or if required template parameters are missing.
    """
    if key not in CATALOG:
        raise KeyError(f"Translation key '{key}' not found in catalog")

    lang_dict = CATALOG[key]

    # Normalize lang code e.g. "kn-IN" -> "kn", "hi_IN" -> "hi"
    norm_lang = (lang or "en").lower().split("-")[0].split("_")[0]

    # Retrieve template, falling back to English
    template = lang_dict.get(norm_lang)
    if template is None:
        template = lang_dict.get("en")
        if template is None:
            raise KeyError(f"No translation found for key '{key}' in '{norm_lang}' or fallback 'en'")

    try:
        return template.format(**params)
    except KeyError as exc:
        raise KeyError(
            f"Missing required parameter {exc} for translation key '{key}' in lang '{norm_lang}'"
        ) from exc
