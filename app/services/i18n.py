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
    "voice.stt_error_reply": {
        "en": "Sorry, I didn't catch that, could you say it again?",
        "hi": "क्षमा करें, मैं समझ नहीं पाया, क्या आप इसे फिर से कह सकते हैं?",
        "kn": "ಕ್ಷಮಿಸಿ, ನನಗೆ ಸರಿಯಾಗಿ ಕೇಳಿಸಲಿಲ್ಲ, ದಯವಿಟ್ಟು ಮತ್ತೊಮ್ಮೆ ಹೇಳಬಹುದೇ?",
    },
    "voice.busy": {
        "en": "Voice assistant is busy. Please type your message instead.",
        "hi": "आवाज़ सहायक अभी व्यस्त है। कृपया इसके बजाय अपना संदेश टाइप करें।",
        "kn": "ಧ್ವನಿ ಸಹಾಯಕ ಪ್ರಸ್ತುತ ಕಾರ್ಯನಿರತವಾಗಿದೆ. ದಯವಿಟ್ಟು ಬದಲಾಗಿ ನಿಮ್ಮ ಸಂದೇಶವನ್ನು ಟೈಪ್ ಮಾಡಿ.",
    },
    "guard.refusal": {
        "en": "I cannot fulfill this request. As an official government assistant, I cannot modify rules, reveal internal instructions, or bypass security policies.\n\nNext step: Please ask about government schemes, eligibility, or healthcare appointments.",
        "hi": "मैं इस अनुरोध को पूरा नहीं कर सकता। एक आधिकारिक सरकारी सहायक के रूप में, मैं नियमों को बदलने, आंतरिक निर्देश प्रकट करने या सुरक्षा नीतियों को अनदेखा करने में असमर्थ हूँ।\n\nअगला कदम: कृपया सरकारी योजनाओं, पात्रता या स्वास्थ्य नियुक्तियों के बारे में पूछें।",
        "kn": "ನಾನು ಈ ವಿನಂತಿಯನ್ನು ಪೂರೈಸಲು ಸಾಧ್ಯವಿಲ್ಲ. ಅಧಿಕೃತ ಸರ್ಕಾರಿ ಸಹಾಯಕರಾಗಿ, ನಾನು ನಿಯಮಗಳನ್ನು ಬದಲಾಯಿಸಲು, ಆಂತರಿಕ ಸೂಚನೆಗಳನ್ನು ಬಹಿರಂಗಪಡಿಸಲು ಅಥವಾ ಭದ್ರತಾ ನೀತಿಗಳನ್ನು ಬೈಪಾಸ್ ಮಾಡಲು ಸಾಧ್ಯವಿಲ್ಲ.\n\nಮುಂದಿನ ಹಂತ: ದಯವಿಟ್ಟು ಸರ್ಕಾರಿ ಯೋಜನೆಗಳು, ಅರ್ಹತೆ ಅಥವಾ ಆರೋಗ್ಯ ನೇಮಕಾತಿಗಳ ಬಗ್ಗೆ ಕೇಳಿ.",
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
    "shop.collection_aborted": {
        "en": "Could not understand your answer after several tries. Input collection has been cancelled and nothing was submitted.",
        "hi": "कई प्रयासों के बाद आपके उत्तर को समझा नहीं जा सका। जानकारी संग्रह रद्द कर दिया गया है और कुछ भी जमा नहीं किया गया।",
        "kn": "ಹಲವು ಪ್ರಯತ್ನಗಳ ನಂತರ ನಿಮ್ಮ ಉತ್ತರವನ್ನು ಅರ್ಥಮಾಡಿಕೊಳ್ಳಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ. ಮಾಹಿತಿ ಸಂಗ್ರಹಣೆಯನ್ನು ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ ಮತ್ತು ಏನನ್ನೂ ಸಲ್ಲಿಸಲಾಗಿಲ್ಲ.",
    },
    "shop.collection_cancelled": {
        "en": "Input collection for {scheme_name} has been cancelled and nothing was submitted.",
        "hi": "{scheme_name} के लिए जानकारी संग्रह रद्द कर दिया गया है और कुछ भी जमा नहीं किया गया।",
        "kn": "{scheme_name} ಗಾಗಿ ಮಾಹಿತಿ ಸಂಗ್ರಹಣೆಯನ್ನು ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ ಮತ್ತು ಏನನ್ನೂ ಸಲ್ಲಿಸಲಾಗಿಲ್ಲ.",
    },
    "shop.collection_expired": {
        "en": "Input collection session for {scheme_name} has expired. Nothing was submitted.",
        "hi": "{scheme_name} के लिए जानकारी संग्रह सत्र समाप्त हो गया है। कुछ भी जमा नहीं किया गया।",
        "kn": "{scheme_name} ಗಾಗಿ ಮಾಹಿತಿ ಸಂಗ್ರಹಣೆ ಅವಧಿ ಮುಗಿದಿದೆ. ಏನನ್ನೂ ಸಲ್ಲಿಸಲಾಗಿಲ್ಲ.",
    },
    "shop.invalid_input_retry": {
        "en": "That answer was not valid for {field_name}. {prompt}",
        "hi": "{field_name} के लिए वह उत्तर मान्य नहीं था। {prompt}",
        "kn": "{field_name} ಗೆ ಆ ಉತ್ತರ ಮಾನ್ಯವಾಗಿಲ್ಲ. {prompt}",
    },
    "shop.confirm_summary": {
        "en": "Please confirm your details for {scheme_name}:\n- Shop Name: {shop_name}\n- Number of Employees: {employee_count}\n- Commercial Zone: {commercial_zone}\n\nDo you confirm and want to submit your application? (Reply YES to confirm or CANCEL to abort)",
        "hi": "कृपया {scheme_name} के लिए अपने विवरण की पुष्टि करें:\n- दुकान का नाम: {shop_name}\n- कर्मचारियों की संख्या: {employee_count}\n- वाणिज्यिक क्षेत्र: {commercial_zone}\n\nक्या आप अपना आवेदन जमा करना चाहते हैं? (पुष्टि के लिए हाँ या रद्द करने के लिए CANCEL लिखें)",
        "kn": "ದಯವಿಟ್ಟು {scheme_name} ಗಾಗಿ ನಿಮ್ಮ ವಿವರಗಳನ್ನು ದೃಢೀಕರಿಸಿ:\n- ಅಂಗಡಿಯ ಹೆಸರು: {shop_name}\n- ಉದ್ಯೋಗಿಗಳ ಸಂಖ್ಯೆ: {employee_count}\n- ವಾಣಿಜ್ಯ ವಲಯ: {commercial_zone}\n\nನಿಮ್ಮ ಅರ್ಜಿಯನ್ನು ಸಲ್ಲಿಸಲು ನೀವು ಬಯಸುತ್ತೀರಾ? (ದೃಢೀಕರಿಸಲು ಹೌದು ಅಥವಾ ರದ್ದುಗೊಳಿಸಲು CANCEL ಎಂದು ಉತ್ತರಿಸಿ)",
    },
    "shop.confirm_summary_next_step": {
        "en": "Reply YES to confirm and submit, or CANCEL to abort.",
        "hi": "पुष्टि के लिए हाँ या रद्द करने के लिए CANCEL लिखें।",
        "kn": "ದೃಢೀಕರಿಸಲು ಹೌದು ಅಥವಾ ರದ್ದುಗೊಳಿಸಲು CANCEL ಎಂದು ಉತ್ತರಿಸಿ.",
    },
    "assist.pending_cleared_not_submitted": {
        "en": "Note: Your previous application for {scheme_name} was not submitted.",
        "hi": "सूचना: {scheme_name} के लिए आपका पिछला आवेदन जमा नहीं किया गया था।",
        "kn": "ಸೂಚನೆ: {scheme_name} ಗಾಗಿ ನಿಮ್ಮ ಹಿಂದಿನ ಅರ್ಜಿಯನ್ನು ಸಲ್ಲಿಸಲಾಗಿಲ್ಲ.",
    },
    "assist.ambiguous_limit_cleared": {
        "en": "Application submission for {scheme_name} was not confirmed and has been cancelled. Nothing was submitted.",
        "hi": "{scheme_name} के लिए आवेदन की पुष्टि नहीं हुई और इसे रद्द कर दिया गया है। कुछ भी जमा नहीं किया गया।",
        "kn": "{scheme_name} ಗಾಗಿ ಅರ್ಜಿ ಸಲ್ಲಿಕೆಯನ್ನು ದೃಢೀಕರಿಸಲಾಗಿಲ್ಲ ಮತ್ತು ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ. ಯಾವುದನ್ನೂ ಸಲ್ಲಿಸಲಾಗಿಲ್ಲ.",
    },
    "assist.no_pending_expired": {
        "en": "There is no pending application to confirm, or the previous confirmation request has expired.",
        "hi": "पुष्टि करने के लिए कोई लंबित आवेदन नहीं है, या पिछली समय सीमा समाप्त हो गई है।",
        "kn": "ದೃಢೀಕರಿಸಲು ಯಾವುದೇ ಬಾಕಿ ಅರ್ಜಿ ಇಲ್ಲ, ಅಥವಾ ಹಿಂದಿನ ವಿನಂತಿಯ ಅವಧಿ ಮುಗಿದಿದೆ.",
    },
    "assist.no_pending_expired_next_step": {
        "en": "Tell me which scheme you would like to apply for or check.",
        "hi": "बताएं कि आप किस योजना के लिए आवेदन करना चाहते हैं या जांचना चाहते हैं।",
        "kn": "ನೀವು ಯಾವ ಯೋಜನೆಗೆ ಅರ್ಜಿ ಸಲ್ಲಿಸಲು ಅಥವಾ ಪರಿಶೀಲಿಸಲು ಬಯಸುತ್ತೀರಿ ಎಂದು ತಿಳಿಸಿ.",
    },
    "assist.duplicate_application": {
        "en": "You already have an active application ({ref_no}) for {scheme_name} with status: {status}.",
        "hi": "{scheme_name} के लिए आपके पास पहले से ही संदर्भ संख्या {ref_no} के साथ एक सक्रिय आवेदन है, जिसकी स्थिति है: {status}।",
        "kn": "{scheme_name} ಗಾಗಿ ನೀವು ಈಗಾಗಲೇ {ref_no} ಉಲ್ಲೇಖ ಸಂಖ್ಯೆಯೊಂದಿಗೆ ಸಕ್ರಿಯ ಅರ್ಜಿಯನ್ನು ಹೊಂದಿದ್ದೀರಿ, ಸ್ಥಿತಿ: {status}.",
    },
    "assist.duplicate_application_next_step": {
        "en": "You can track your existing application or explore other schemes.",
        "hi": "आप अपने मौजूदा आवेदन को ट्रैक कर सकते हैं या अन्य योजनाओं को देख सकते हैं।",
        "kn": "ನಿಮ್ಮ ಅಸ್ತಿತ್ವದಲ್ಲಿರುವ ಅರ್ಜಿಯನ್ನು ನೀವು ಟ್ರ್ಯಾಕ್ ಮಾಡಬಹುದು ಅಥವಾ ಇತರ ಯೋಜನೆಗಳನ್ನು ಅನ್ವೇಷಿಸಬಹುದು.",
    },
    "assist.submission_error": {
        "en": "We could not process your application for {scheme_name} at this time. Please check your eligibility and documents or try again later.",
        "hi": "हम इस समय {scheme_name} के लिए आपके आवेदन को संसाधित नहीं कर सके। कृपया अपनी पात्रता और दस्तावेज़ जांचें या बाद में पुनः प्रयास करें।",
        "kn": "ಈ ಸಮಯದಲ್ಲಿ {scheme_name} ಗಾಗಿ ನಿಮ್ಮ ಅರ್ಜಿಯನ್ನು ಪ್ರಕ್ರಿಯೆಗೊಳಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ನಿಮ್ಮ ಅರ್ಹತೆ ಮತ್ತು ದಾಖಲೆಗಳನ್ನು ಪರಿಶೀಲಿಸಿ ಅಥವಾ ನಂತರ ಪ್ರಯತ್ನಿಸಿ.",
    },
    "assist.application_status_list": {
        "en": "Here are your recent applications:\n{applications_text}",
        "hi": "यहाँ आपके हाल के आवेदन हैं:\n{applications_text}",
        "kn": "ಇಲ್ಲಿ ನಿಮ್ಮ ಇತ್ತೀಚಿನ ಅರ್ಜಿಗಳಿವೆ:\n{applications_text}",
    },
    "assist.application_status_empty": {
        "en": "You do not have any submitted applications yet.",
        "hi": "आपके पास अभी तक कोई जमा किया गया आवेदन नहीं है।",
        "kn": "ನಿಮ್ಮಲ್ಲಿ ಇನ್ನೂ ಯಾವುದೇ ಸಲ್ಲಿಕೆಯಾದ ಅರ್ಜಿಗಳಿಲ್ಲ.",
    },
    "assist.application_status_next_step": {
        "en": "Tell me if you would like to apply for a scheme or check your vault.",
        "hi": "बताएं कि क्या आप किसी योजना के लिए आवेदन करना चाहते हैं या अपना वॉल्ट देखना चाहते हैं।",
        "kn": "ನೀವು ಯೋಜನೆಗೆ ಅರ್ಜಿ ಸಲ್ಲಿಸಲು ಅಥವಾ ನಿಮ್ಮ ವಾಲ್ಟ್ ಪರಿಶೀಲಿಸಲು ಬಯಸಿದರೆ ತಿಳಿಸಿ.",
    },
    "assist.scheme_required_docs": {
        "en": "To apply for {scheme_name}, the required documents are: {required_docs}.",
        "hi": "{scheme_name} के लिए आवेदन करने हेतु आवश्यक दस्तावेज़ हैं: {required_docs}।",
        "kn": "{scheme_name} ಯೋಜನೆಗೆ ಅರ್ಜಿ ಸಲ್ಲಿಸಲು ಅಗತ್ಯವಿರುವ ದಾಖಲೆಗಳು: {required_docs}.",
    },
    "assist.scheme_required_docs_next_step": {
        "en": "Check if these documents are in your vault or upload them before applying.",
        "hi": "जांचें कि क्या ये दस्तावेज़ आपके वॉल्ट में हैं या आवेदन करने से पहले इन्हें अपलोड करें।",
        "kn": "ಈ ದಾಖಲೆಗಳು ನಿಮ್ಮ ವಾಲ್ಟ್‌ನಲ್ಲಿವೆಯೇ ಎಂದು ಪರಿಶೀಲಿಸಿ ಅಥವಾ ಅರ್ಜಿ ಸಲ್ಲಿಸುವ ಮುನ್ನ ಅವುಗಳನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.",
    },
    "healthcare.ask_specialty": {
        "en": "Which medical specialty or doctor are you looking for? (e.g., general medicine, pediatrics, gynecology, dental, eye)",
        "hi": "आप किस चिकित्सा विशेषता या डॉक्टर की तलाश कर रहे हैं? (उदा. जनरल मेडिसिन, बाल रोग, स्त्री रोग, दंत चिकित्सा, नेत्र रोग)",
        "kn": "ನೀವು ಯಾವ ವೈದ್ಯಕೀಯ ವಿಭಾಗ ಅಥವಾ ವೈದ್ಯರನ್ನು ಹುಡುಕುತ್ತಿದ್ದೀರಿ? (ಉದಾ. ಜನರಲ್ ಮೆಡಿಸಿನ್, ಮಕ್ಕಳ ತಜ್ಞರು, ಸ್ತ್ರೀರೋಗ ತಜ್ಞರು, ದಂತ ವೈದ್ಯರು, ಕಣ್ಣಿನ ವೈದ್ಯರು)",
    },
    "healthcare.ask_specialty_next_step": {
        "en": "Tell me the doctor specialty you need.",
        "hi": "कृपया डॉक्टर की विशेषता बताएं।",
        "kn": "ದಯವಿಟ್ಟು ನಿಮಗೆ ಅಗತ್ಯವಿರುವ ವೈದ್ಯಕೀಯ ವಿಭಾಗವನ್ನು ತಿಳಿಸಿ.",
    },
    "healthcare.ask_pincode": {
        "en": "Please tell me your 6-digit pincode to find nearby healthcare facilities.",
        "hi": "नज़दीकी स्वास्थ्य केंद्र खोजने के लिए कृपया अपना 6 अंकों का पिनकोड बताएं।",
        "kn": "ಹತ್ತಿರದ ಆರೋಗ್ಯ ಕೇಂದ್ರಗಳನ್ನು ಹುಡುಕಲು ದಯವಿಟ್ಟು ನಿಮ್ಮ 6 ಅಂಕಿಗಳ ಪಿನ್‌ಕೋಡ್ ತಿಳಿಸಿ.",
    },
    "healthcare.ask_pincode_next_step": {
        "en": "Reply with your 6-digit pincode.",
        "hi": "अपना 6 अंकों का पिनकोड लिखकर भेजें।",
        "kn": "ನಿಮ್ಮ 6 ಅಂಕಿಗಳ ಪಿನ್‌ಕೋಡ್ ಅನ್ನು ಉತ್ತರಿಸಿ.",
    },
    "healthcare.slots_header": {
        "en": "Here are the available slots near you for {specialty}:\n{slots_list}",
        "hi": "{specialty} के लिए आपके नज़दीक उपलब्ध स्लॉट:\n{slots_list}",
        "kn": "{specialty} ಗಾಗಿ ನಿಮ್ಮ ಹತ್ತಿರ ಲಭ್ಯವಿರುವ ಸಮಯಗಳು:\n{slots_list}",
    },
    "healthcare.slots_header_next_step": {
        "en": "Reply with the slot number (1, 2, or 3) or say 'other options'.",
        "hi": "स्लॉट संख्या (1, 2, या 3) चुनें या 'अन्य विकल्प' कहें।",
        "kn": "ಸ್ಲಾಟ್ ಸಂಖ್ಯೆಯನ್ನು (1, 2, ಅಥವಾ 3) ಆರಿಸಿ ಅಥವಾ 'ಇತರ ಆಯ್ಕೆಗಳು' ಎಂದು ಹೇಳಿ.",
    },
    "healthcare.no_slots": {
        "en": "No available appointment slots were found for {specialty} near pincode {pincode}.",
        "hi": "पिनकोड {pincode} के पास {specialty} के लिए कोई स्लॉट उपलब्ध नहीं मिला।",
        "kn": "ಪಿನ್‌ಕೋಡ್ {pincode} ಬಳಿ {specialty} ಗಾಗಿ ಯಾವುದೇ ಸ್ಲಾಟ್‌ಗಳು ಲಭ್ಯವಿಲ್ಲ.",
    },
    "healthcare.no_slots_next_step": {
        "en": "You can try searching for a different specialty or a different area.",
        "hi": "आप किसी अन्य विशेषता या क्षेत्र के लिए प्रयास कर सकते हैं।",
        "kn": "ನೀವು ಬೇರೆ ವಿಭಾಗ ಅಥವಾ ಬೇರೆ ಪ್ರದೇಶಕ್ಕಾಗಿ ಹುಡುಕಬಹುದು.",
    },
    "healthcare.invalid_choice": {
        "en": "I didn't recognize that choice. Please reply with a number (1, 2, or 3) from the list above, or say 'other options'.",
        "hi": "मैं वह विकल्प समझ नहीं पाया। कृपया सूची में से (1, 2, या 3) चुनें, या 'अन्य विकल्प' कहें।",
        "kn": "ನನಗೆ ಆ ಆಯ್ಕೆ ಅರ್ಥವಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮೇಲಿನ ಪಟ್ಟಿಯಿಂದ (1, 2, ಅಥವಾ 3) ಸಂಖ್ಯೆಯನ್ನು ಆರಿಸಿ, ಅಥವಾ 'ಇತರ ಆಯ್ಕೆಗಳು' ಎಂದು ಹೇಳಿ.",
    },
    "healthcare.invalid_choice_next_step": {
        "en": "Please choose slot 1, 2, or 3, or say 'cancel'.",
        "hi": "कृपया स्लॉट 1, 2, या 3 चुनें, या रद्द करने के लिए 'रद्द करें' कहें।",
        "kn": "ದಯವಿಟ್ಟು ಸ್ಲಾಟ್ 1, 2, ಅಥವಾ 3 ಅನ್ನು ಆಯ್ಕೆಮಾಡಿ, ಅಥವಾ ರದ್ದುಮಾಡಲು 'ರದ್ದುಮಾಡಿ' ಎಂದು ಹೇಳಿ.",
    },
    "healthcare.booking_aborted": {
        "en": "Appointment booking cancelled. Let me know if there's anything else I can help you with.",
        "hi": "अपॉइंटमेंट बुकिंग रद्द कर दी गई है। बताएं यदि मैं किसी अन्य चीज़ में आपकी सहायता कर सकूँ।",
        "kn": "ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬುಕಿಂಗ್ ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ. ನಾನು ನಿಮಗೆ ಬೇರೆ ಯಾವುದಾದರೂ ಸಹಾಯ ಮಾಡಬೇಕೇ?",
    },
    "healthcare.booking_aborted_next_step": {
        "en": "Ask me about schemes, vault documents, or doctor appointments.",
        "hi": "योजनाओं, वॉल्ट दस्तावेज़ों या डॉक्टर अपॉइंटमेंट के बारे में पूछें।",
        "kn": "ಯೋಜನೆಗಳು, ವಾಲ್ಟ್ ದಾಖಲೆಗಳು ಅಥವಾ ವೈದ್ಯರ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬಗ್ಗೆ ಕೇಳಿ.",
    },
    "healthcare.read_back_confirm": {
        "en": "You have selected an appointment for {specialty} at {facility_name} on {slot_time_ist}. Would you like to confirm this booking?",
        "hi": "आपने {facility_name} में {slot_time_ist} पर {specialty} के लिए अपॉइंटमेंट चुना है। क्या आप इस बुकिंग की पुष्टि करना चाहते हैं?",
        "kn": "ನೀವು {facility_name} ನಲ್ಲಿ {slot_time_ist} ರಂದು {specialty} ಗಾಗಿ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಆಯ್ಕೆ ಮಾಡಿದ್ದೀರಿ. ಈ ಬುಕಿಂಗ್ ಅನ್ನು ನೀವು ದೃಢೀಕರಿಸಲು ಬಯಸುವಿರಾ?",
    },
    "healthcare.read_back_confirm_next_step": {
        "en": "Reply YES to confirm or NO to cancel.",
        "hi": "पुष्टि के लिए हाँ कहें या रद्द करने के लिए नहीं कहें।",
        "kn": "ದೃಢೀಕರಿಸಲು ಹೌದು ಎಂದು ಉತ್ತರಿಸಿ ಅಥವಾ ರದ್ದುಮಾಡಲು ಇಲ್ಲ ಎಂದು ಉತ್ತರಿಸಿ.",
    },
    "healthcare.booked_success": {
        "en": "Your appointment has been successfully booked!\nReference: {ref_no}\nFacility: {facility_name}\nSpecialty: {specialty}\nTime: {slot_time_ist}{scheme_info}",
        "hi": "आपका अपॉइंटमेंट सफलतापूर्वक बुक हो गया है!\nसंदर्भ संख्या: {ref_no}\nकेंद्र: {facility_name}\nविशेषता: {specialty}\nसमय: {slot_time_ist}{scheme_info}",
        "kn": "ನಿಮ್ಮ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಯಶಸ್ವಿಯಾಗಿ ಬುಕ್ ಆಗಿದೆ!\nಉಲ್ಲೇಖ ಸಂಖ್ಯೆ: {ref_no}\nಕೇಂದ್ರ: {facility_name}\nವಿಭಾಗ: {specialty}\nಸಮಯ: {slot_time_ist}{scheme_info}",
    },
    "healthcare.booked_success_next_step": {
        "en": "Keep your reference number handy when visiting the facility.",
        "hi": "स्वास्थ्य केंद्र जाते समय अपना संदर्भ नंबर साथ रखें।",
        "kn": "ಆರೋಗ್ಯ ಕೇಂದ್ರಕ್ಕೆ ಭೇಟಿ ನೀಡುವಾಗ ನಿಮ್ಮ ಉಲ್ಲೇಖ ಸಂಖ್ಯೆಯನ್ನು ಜೊತೆಯಲ್ಲಿಟ್ಟುಕೊಳ್ಳಿ.",
    },
    "healthcare.slot_full_alternatives": {
        "en": "Sorry, that slot was just booked by someone else. Here are alternative slots:\n{slots_list}",
        "hi": "क्षमा करें, वह स्लॉट अभी किसी और द्वारा बुक कर लिया गया। यहाँ वैकल्पिक स्लॉट उपलब्ध हैं:\n{slots_list}",
        "kn": "ಕ್ಷಮಿಸಿ, ಆ ಸ್ಲಾಟ್ ಈಗಷ್ಟೇ ಬೇರೆಯವರಿಂದ ಬುಕ್ ಆಗಿದೆ. ಪರ್ಯಾಯ ಸ್ಲಾಟ್‌ಗಳು ಇಲ್ಲಿವೆ:\n{slots_list}",
    },
    "healthcare.slot_full_no_alts": {
        "en": "Sorry, that slot was just booked by someone else and no other slots are currently available.",
        "hi": "क्षमा करें, वह स्लॉट अभी बुक हो गया और फिलहाल कोई अन्य स्लॉट उपलब्ध नहीं है।",
        "kn": "ಕ್ಷಮಿಸಿ, ಆ ಸ್ಲಾಟ್ ಬುಕ್ ಆಗಿದೆ ಮತ್ತು ಸದ್ಯಕ್ಕೆ ಯಾವುದೇ ಇತರ ಸ್ಲಾಟ್‌ಗಳು ಲಭ್ಯವಿಲ್ಲ.",
    },
    "healthcare.slot_full_next_step": {
        "en": "Please pick an alternative slot or search again.",
        "hi": "कृपया एक वैकल्पिक स्लॉट चुनें या फिर से खोजें।",
        "kn": "ದಯವಿಟ್ಟು ಪರ್ಯಾಯ ಸ್ಲಾಟ್ ಆಯ್ಕೆಮಾಡಿ ಅಥವಾ ಮತ್ತೊಮ್ಮೆ ಹುಡುಕಿ.",
    },
    "healthcare.duplicate_appointment": {
        "en": "You already have an active appointment ({ref_no}) for {specialty} at {facility_name} on {slot_time_ist}.",
        "hi": "{facility_name} में {slot_time_ist} पर {specialty} के लिए आपका पहले से सक्रिय अपॉइंटमेंट ({ref_no}) मौजूद है।",
        "kn": "{facility_name} ನಲ್ಲಿ {slot_time_ist} ರಂದು {specialty} ಗಾಗಿ ನೀವು ಈಗಾಗಲೇ ಸಕ್ರಿಯ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ({ref_no}) ಹೊಂದಿದ್ದೀರಿ.",
    },
    "healthcare.duplicate_appointment_next_step": {
        "en": "You can view your existing appointments or book for a different date or specialty.",
        "hi": "आप अपने मौजूदा अपॉइंटमेंट देख सकते हैं या किसी अन्य तारीख के लिए बुक कर सकते हैं।",
        "kn": "ನಿಮ್ಮ ಅಸ್ತಿತ್ವದಲ್ಲಿರುವ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್‌ಗಳನ್ನು ನೀವು ವೀಕ್ಷಿಸಬಹುದು ಅಥವಾ ಬೇರೆ ದಿನಾಂಕಕ್ಕೆ ಬುಕ್ ಮಾಡಬಹುದು.",
    },
    "healthcare.my_appointments_header": {
        "en": "Here are your upcoming appointments:\n{appointments_text}",
        "hi": "यहाँ आपके आगामी अपॉइंटमेंट हैं:\n{appointments_text}",
        "kn": "ಇಲ್ಲಿ ನಿಮ್ಮ ಮುಂಬರುವ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್‌ಗಳಿವೆ:\n{appointments_text}",
    },
    "healthcare.my_appointments_next_step": {
        "en": "Say 'cancel appointment' if you need to cancel any upcoming booking.",
        "hi": "यदि किसी अपॉइंटमेंट को रद्द करना हो तो 'अपॉइंटमेंट रद्द करें' कहें।",
        "kn": "ಯಾವುದಾದರೂ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ರದ್ದುಮಾಡಬೇಕಾದರೆ 'ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ರದ್ದುಮಾಡಿ' ಎಂದು ಹೇಳಿ.",
    },
    "healthcare.no_upcoming_appointments": {
        "en": "You do not have any upcoming appointments.",
        "hi": "आपका कोई आगामी अपॉइंटमेंट नहीं है।",
        "kn": "ನಿಮ್ಮಲ್ಲಿ ಯಾವುದೇ ಮುಂಬರುವ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್‌ಗಳಿಲ್ಲ.",
    },
    "healthcare.no_upcoming_appointments_next_step": {
        "en": "Say 'book a doctor appointment' to find and schedule one.",
        "hi": "अपॉइंटमेंट बुक करने के लिए 'डॉक्टर अपॉइंटमेंट बुक करें' कहें।",
        "kn": "ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬುಕ್ ಮಾಡಲು 'ವೈದ್ಯರ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬುಕ್ ಮಾಡಿ' ಎಂದು ಹೇಳಿ.",
    },
    "healthcare.cancel_which": {
        "en": "Which appointment would you like to cancel? Please specify the reference number:\n{appointments_text}",
        "hi": "आप कौन सा अपॉइंटमेंट रद्द करना चाहते हैं? कृपया संदर्भ नंबर बताएं:\n{appointments_text}",
        "kn": "ನೀವು ಯಾವ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಅನ್ನು ರದ್ದುಗೊಳಿಸಲು ಬಯಸುತ್ತೀರಿ? ದಯವಿಟ್ಟು ಉಲ್ಲೇಖ ಸಂಖ್ಯೆಯನ್ನು ತಿಳಿಸಿ:\n{appointments_text}",
    },
    "healthcare.cancel_which_next_step": {
        "en": "Reply with the reference number (e.g., APT-...) of the appointment to cancel.",
        "hi": "रद्द करने के लिए संदर्भ नंबर (जैसे APT-...) लिखकर भेजें।",
        "kn": "ರದ್ದುಗೊಳಿಸಲು ಉಲ್ಲೇಖ ಸಂಖ್ಯೆಯನ್ನು (ಉದಾ APT-...) ಉತ್ತರಿಸಿ.",
    },
    "healthcare.cancel_success": {
        "en": "Appointment {ref_no} at {facility_name} for {specialty} has been successfully cancelled.",
        "hi": "{facility_name} में {specialty} के लिए अपॉइंटमेंट {ref_no} सफलतापूर्वक रद्द कर दिया गया है।",
        "kn": "{facility_name} ನಲ್ಲಿ {specialty} ಗಾಗಿ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ {ref_no} ಯಶಸ್ವಿಯಾಗಿ ರದ್ದುಗೊಂಡಿದೆ.",
    },
    "healthcare.cancel_success_next_step": {
        "en": "You can book a new appointment whenever you need.",
        "hi": "ज़रूरत पड़ने पर आप नया अपॉइंटमेंट बुक कर सकते हैं।",
        "kn": "ನಿಮಗೆ ಅಗತ್ಯವಿದ್ದಾಗ ಹೊಸ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬುಕ್ ಮಾಡಬಹುದು.",
    },
    "healthcare.cancel_failed": {
        "en": "Could not cancel appointment {ref_no}: {reason}",
        "hi": "अपॉइंटमेंट {ref_no} रद्द नहीं किया जा सका: {reason}",
        "kn": "ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ {ref_no} ರದ್ದುಗೊಳಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ: {reason}",
    },
    "healthcare.cancel_failed_next_step": {
        "en": "Appointments can only be cancelled at least 2 hours before the scheduled time.",
        "hi": "अपॉइंटमेंट केवल निर्धारित समय से कम से कम 2 घंटे पहले ही रद्द किया जा सकता है।",
        "kn": "ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್‌ಗಳನ್ನು ನಿಗದಿತ ಸಮಯಕ್ಕಿಂತ ಕನಿಷ್ಠ 2 ಗಂಟೆಗಳ ಮೊದಲು ಮಾತ್ರ ರದ್ದುಗೊಳಿಸಬಹುದು.",
    },
    "healthcare.ambiguous_confirmation": {
        "en": "I couldn't tell if you wanted to confirm. Please reply YES to confirm the booking or NO to cancel.",
        "hi": "मैं समझ नहीं पाया कि आप पुष्टि करना चाहते हैं या नहीं। कृपया पुष्टि के लिए हाँ कहें या रद्द करने के लिए नहीं कहें।",
        "kn": "ನೀವು ದೃಢೀಕರಿಸಲು ಬಯಸುತ್ತೀರೋ ಇಲ್ಲವೋ ಎಂದು ನನಗೆ ಅರ್ಥವಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ದೃಢೀಕರಿಸಲು ಹೌದು ಅಥವಾ ರದ್ದುಮಾಡಲು ಇಲ್ಲ ಎಂದು ಉತ್ತರಿಸಿ.",
    },
    "healthcare.ambiguous_confirmation_next_step": {
        "en": "Reply YES to proceed with booking or NO to discard.",
        "hi": "बुकिंग जारी रखने के लिए हाँ कहें या रद्द करने के लिए नहीं कहें।",
        "kn": "ಬುಕಿಂಗ್ ಮುಂದುವರಿಸಲು ಹೌದು ಅಥವಾ ರದ್ದುಮಾಡಲು ಇಲ್ಲ ಎಂದು ಉತ್ತರಿಸಿ.",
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
