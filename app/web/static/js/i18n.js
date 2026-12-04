// JANASEVA AI - Multilingual Internationalization (en, hi, kn)

const LANG_STORAGE_KEY = 'govai.lang';
let memoryLang = 'en';

const translations = {
    en: {
        'brand.title': 'JANASEVA AI',
        'brand.subtitle': 'Unified Citizen Welfare & Public Services',
        'portal.karnataka': 'Government of Karnataka • Unified Citizen Welfare & Public Services',
        'helpline': 'Helpline: 1902 / 080-22220000',
        'nav.home': 'Home',
        'nav.schemes': 'Welfare Schemes',
        'nav.healthcare': 'Healthcare',
        'nav.shop': 'Shop Registration',
        'nav.dashboard': 'Dashboard',
        'nav.documents': 'Document Vault',
        'nav.applications': 'Track Applications',
        'nav.login': 'Sign In',
        'nav.register': 'Register',
        'nav.officer_portal': 'Officer Desk →',
        'nav.citizen_view': 'Citizen Portal →',
        'nav.logout': 'Logout',
        'auth.login_title': 'Citizen Login',
        'auth.login_subtitle': 'Enter your registered mobile number to receive a secure OTP',
        'auth.phone_label': 'Mobile Number',
        'auth.phone_placeholder': '10-digit mobile number',
        'auth.send_otp': 'Send OTP',
        'auth.otp_label': 'Enter 6-Digit OTP',
        'auth.otp_placeholder': '6-digit OTP code',
        'auth.verify_otp': 'Verify & Sign In',
        'auth.change_phone': 'Change Number',
        'auth.no_account': 'Do not have an account?',
        'auth.register_here': 'Register as a citizen',
        'auth.register_title': 'New Citizen Registration',
        'auth.register_subtitle': 'Create your unified citizen profile to access social welfare benefits',
        'auth.name_label': 'Full Name',
        'auth.dob_label': 'Date of Birth',
        'auth.gender_label': 'Gender',
        'auth.income_label': 'Annual Family Income (₹)',
        'auth.caste_label': 'Category / Caste',
        'auth.register_btn': 'Create Citizen Profile',
        'auth.already_account': 'Already registered?',
        'auth.sign_in_here': 'Sign in here',
        'auth.officer_login_title': 'Officer Sign In',
        'auth.officer_name_label': 'Officer Username',
        'auth.officer_password_label': 'Password',
        'auth.officer_sign_in_btn': 'Sign In to Officer Desk',
        'action.submit': 'Submit',
        'action.cancel': 'Cancel',
        'action.retry': 'Retry',
        'action.filter': 'Filter',
        'action.search': 'Search',
        'action.view_details': 'View Details',
        'action.apply_now': 'Apply Now',
        'action.upload': 'Upload Document',
        'action.approve': 'Approve',
        'action.reject': 'Reject',
        'status.AUTO_APPROVED': 'Auto Approved',
        'status.APPROVED': 'Approved',
        'status.OFFICER_REVIEW': 'Officer Review',
        'status.MISSING_DOCS': 'Missing Documents',
        'status.REJECTED': 'Rejected',
        'status.SUBMITTED': 'Submitted',
        'status.DRAFT': 'Draft',
        'status.VERIFIED': 'Verified',
        'status.NEEDS_REVIEW': 'Needs Review',
        'status.PENDING': 'Pending Verification',
        'status.SUPERSEDED': 'Superseded',
        'status.BOOKED': 'Booked',
        'status.CANCELLED': 'Cancelled',
        'status.COMPLETED': 'Completed',
        'status.FAILED': 'Failed',
        'status.ACTIVE': 'Active',
        'status.ENDED': 'Ended',
        'status.DONE': 'Done',
        'status.DELIVERED': 'Delivered',

        // Healthcare
        'health.search_title': 'Find Nearby Healthcare Facilities & Clinics',
        'health.search_btn': 'Search Facilities',
        'health.pincode_label': 'Postal Pincode',
        'health.specialty_label': 'Medical Specialty',
        'health.all_specialties': 'All Specialties',
        'health.spec_general': 'General Medicine',
        'health.spec_pediatrics': 'Pediatrics (Child Health)',
        'health.spec_gynecology': 'Gynecology (Women Health)',
        'health.spec_dental': 'Dental Care',
        'health.spec_eye': 'Eye Care (Ophthalmology)',
        'health.tab_facilities': 'Facilities & Available Slots',
        'health.tab_appointments': 'My Appointments',
        'health.book_slot': 'Book Slot',
        'health.cancel_appointment': 'Cancel Appointment',
        'health.two_hour_rule': 'Appointments can only be cancelled at least 2 hours before the scheduled slot time.',
        'health.slot_full_msg': 'The requested appointment slot is full. Please choose an alternative below:',
        'health.duplicate_msg': 'You already have a booked appointment for this specialty on this date.',

        // Shop
        'shop.title': 'Karnataka Shops & Commercial Establishments Registration',
        'shop.officer_review_notice': 'Notice: Self-declared fields (employee headcount and commercial zoning) will be independently audited and verified on-site by a municipal labour officer. Submitting false declarations may lead to licence revocation.',
        'shop.check_btn': 'Check Trade Licence Eligibility',
        'shop.apply_btn': 'Submit Shop Registration',
        'shop.field_shop_name': 'Trade / Shop Name',
        'shop.field_employee_count': 'Total Employee Headcount',
        'shop.field_commercial_zone': 'Located in Designated Commercial Zone',
        'shop.prompt_shop_name': 'Trade / Shop Name',
        'shop.prompt_employee_count': 'Total Employee Headcount',
        'shop.prompt_commercial_zone': 'Located in Designated Commercial Zone',

        // Notifications
        'notif.title_default': 'Notice',
        'notif.type.APPOINTMENT_BOOKED': 'Healthcare Appointment Confirmed',
        'notif.type.APPOINTMENT_CANCELLED': 'Healthcare Appointment Cancelled',
        'notif.type.DOCUMENTS_REQUESTED': 'Document Upload Requested',
        'notif.type.APPLICATION_APPROVED': 'Application Approved',
        'notif.type.APPLICATION_REJECTED': 'Application Rejected',
        'notif.type.APPLICATION_STATUS': 'Application Status Update',
        'notif.type.OFFICER_REVIEW': 'Officer Scrutiny Scheduled',
        'notif.type.SYSTEM': 'System Notification',
        'notif.type.GENERAL': 'Citizen Alert',
        'voice.busy': 'Voice assistant is busy. Please type your message instead.',

        // Home Page
        'home.hero.tag': '🇮🇳 Digital Governance Initiative',
        'home.hero.headline': 'AI-Powered Citizen Services & Welfare Discovery',
        'home.hero.subtext': 'Access statutory government schemes, scholarship grants, healthcare clinics, and business registrations in Kannada, Hindi, and English with automated eligibility checking.',
        'home.hero.cta_schemes': 'Discover Welfare Schemes →',
        'home.hero.cta_register': 'Register as Citizen',
        'home.hero.cta_dashboard': 'My Dashboard',
        'home.stats.schemes_label': 'Active State Schemes',
        'home.stats.eligibility_label': 'Deterministic Eligibility',
        'home.stats.languages_label': 'Languages Supported',
        'home.stats.ocr_value': 'Instant',
        'home.stats.ocr_label': 'OCR Consistency Check',
        'home.domains.heading': 'Public Service Domains',
        'home.domains.subtitle': 'Select a municipal or welfare service domain to begin your digital application',
        'home.domains.welfare.title': 'Welfare Scheme Access',
        'home.domains.welfare.desc': 'Direct Benefit Transfer (DBT), financial aid for women, and graduate unemployment allowances.',
        'home.domains.welfare.cta': 'Explore Schemes →',
        'home.domains.healthcare.title': 'Local Healthcare Services',
        'home.domains.healthcare.desc': 'Find nearby Primary Health Centers (PHCs) and government empaneled clinics.',
        'home.domains.healthcare.cta': 'Find Healthcare →',
        'home.domains.scholarship.title': 'Student Scholarship Support',
        'home.domains.scholarship.desc': 'Post-matric tuition fee grants, merit assistance, and educational stipends.',
        'home.domains.scholarship.cta': 'View Scholarships →',
        'home.domains.shop.title': 'Shop Registration',
        'home.domains.shop.desc': 'Statutory registration certificate under the Karnataka Shops & Commercial Establishments Act.',
        'home.domains.shop.cta': 'Register Enterprise →',
        'home.domains.documents.title': 'Document Vault',
        'home.domains.documents.desc': 'Automated OCR extraction and pre-verified storage for Aadhaar, Income, and Caste certificates.',
        'home.domains.documents.cta': 'Access Vault →',
        'home.domains.officer.title': 'Officer Desk',
        'home.domains.officer.desc': 'Dedicated back-office portal for verification officers to review dossiers and record decisions.',
        'home.domains.officer.cta': 'Officer Login →',
        'home.featured.heading': 'Popular Welfare Programs',
        'home.featured.subtitle': 'Immediate digital application available with step-by-step guidance',
        'home.featured.view_all': 'View All Schemes →',
        'home.featured.card_cta': 'View details and apply →',
    },
    hi: {
        'brand.title': 'जनसेवा AI',
        'brand.subtitle': 'एकीकृत नागरिक कल्याण और सार्वजनिक सेवाएं',
        'portal.karnataka': 'कर्नाटक सरकार • एकीकृत नागरिक कल्याण एवं लोक सेवाएं',
        'helpline': 'हेल्पलाइन: 1902 / 080-22220000',
        'nav.home': 'होम',
        'nav.schemes': 'कल्याणकारी योजनाएं',
        'nav.healthcare': 'स्वास्थ्य सेवा',
        'nav.shop': 'दुकान पंजीकरण',
        'nav.dashboard': 'डैशबोर्ड',
        'nav.documents': 'दस्तावेज़ वॉल्ट',
        'nav.applications': 'आवेदन ट्रैक करें',
        'nav.login': 'लॉग इन करें',
        'nav.register': 'पंजीकरण करें',
        'nav.officer_portal': 'अधिकारी पोर्टल →',
        'nav.citizen_view': 'नागरिक पोर्टल →',
        'nav.logout': 'लॉग आउट',
        'auth.login_title': 'नागरिक लॉगिन',
        'auth.login_subtitle': 'सुरक्षित OTP प्राप्त करने के लिए अपना मोबाइल नंबर दर्ज करें',
        'auth.phone_label': 'मोबाइल नंबर',
        'auth.phone_placeholder': '10 अंकों का मोबाइल नंबर',
        'auth.send_otp': 'OTP भेजें',
        'auth.otp_label': '6 अंकों का OTP दर्ज करें',
        'auth.otp_placeholder': '6 अंकों का OTP कोड',
        'auth.verify_otp': 'सत्यापित करें और लॉगिन करें',
        'auth.change_phone': 'नंबर बदलें',
        'auth.no_account': 'खाता नहीं है?',
        'auth.register_here': 'नागरिक के रूप में पंजीकरण करें',
        'auth.register_title': 'नया नागरिक पंजीकरण',
        'auth.register_subtitle': 'कल्याणकारी योजनाओं का लाभ उठाने के लिए अपनी प्रोफ़ाइल बनाएं',
        'auth.name_label': 'पूरा नाम',
        'auth.dob_label': 'जन्म तिथि',
        'auth.gender_label': 'लिंग',
        'auth.income_label': 'वार्षिक पारिवारिक आय (₹)',
        'auth.caste_label': 'श्रेणी / जाति',
        'auth.register_btn': 'नागरिक प्रोफ़ाइल बनाएं',
        'auth.already_account': 'पहले से पंजीकृत हैं?',
        'auth.sign_in_here': 'यहाँ लॉगिन करें',
        'auth.officer_login_title': 'अधिकारी लॉगिन',
        'auth.officer_name_label': 'अधिकारी का नाम',
        'auth.officer_password_label': 'पासवर्ड',
        'auth.officer_sign_in_btn': 'अधिकारी डेस्क में लॉगिन करें',
        'action.submit': 'जमा करें',
        'action.cancel': 'रद्द करें',
        'action.retry': 'पुनः प्रयास करें',
        'action.filter': 'फ़िल्टर',
        'action.search': 'खोजें',
        'action.view_details': 'विवरण देखें',
        'action.apply_now': 'अभी आवेदन करें',
        'action.upload': 'दस्तावेज़ अपलोड करें',
        'action.approve': 'स्वीकृत करें',
        'action.reject': 'अस्वीकार करें',
        'status.AUTO_APPROVED': 'स्वचालित स्वीकृत',
        'status.APPROVED': 'स्वीकृत',
        'status.OFFICER_REVIEW': 'अधिकारी समीक्षा',
        'status.MISSING_DOCS': 'दस्तावेज़ अनुपलब्ध',
        'status.REJECTED': 'अस्वीकृत',
        'status.SUBMITTED': 'प्रस्तुत',
        'status.DRAFT': 'ड्राफ्ट',
        'status.VERIFIED': 'सत्यापित',
        'status.NEEDS_REVIEW': 'समीक्षा आवश्यक',
        'status.PENDING': 'प्रक्रियाधीन',
        'status.SUPERSEDED': 'प्रतिस्थापित',
        'status.BOOKED': 'बुक किया गया',
        'status.CANCELLED': 'रद्द किया गया',
        'status.COMPLETED': 'पूर्ण हुआ',
        'status.FAILED': 'विफल',
        'status.ACTIVE': 'सक्रिय',
        'status.ENDED': 'समाप्त',
        'status.DONE': 'सम्पन्न',
        'status.DELIVERED': 'वितरित',

        // Healthcare
        'health.search_title': 'निकटवर्ती स्वास्थ्य केंद्र एवं क्लिनिक खोजें',
        'health.search_btn': 'सुविधाएं खोजें',
        'health.pincode_label': 'डाक पिनकोड',
        'health.specialty_label': 'चिकित्सा विशेषज्ञता',
        'health.all_specialties': 'सभी विशेषज्ञताएं',
        'health.spec_general': 'सामान्य चिकित्सा',
        'health.spec_pediatrics': 'बाल रोग (शिशु स्वास्थ्य)',
        'health.spec_gynecology': 'स्त्री रोग (महिला स्वास्थ्य)',
        'health.spec_dental': 'दंत चिकित्सा',
        'health.spec_eye': 'नेत्र चिकित्सा',
        'health.tab_facilities': 'स्वास्थ्य केंद्र एवं उपलब्ध स्लॉट',
        'health.tab_appointments': 'मेरे अपॉइंटमेंट्स',
        'health.book_slot': 'स्लॉट बुक करें',
        'health.cancel_appointment': 'अपॉइंटमेंट रद्द करें',
        'health.two_hour_rule': 'अपॉइंटमेंट को केवल निर्धारित स्लॉट समय से कम से कम 2 घंटे पहले ही रद्द किया जा सकता है।',
        'health.slot_full_msg': 'अनुरोधित स्लॉट भर गया है। कृपया नीचे उपलब्ध विकल्प चुनें:',
        'health.duplicate_msg': 'आपके पास इस तिथि पर इस विशेषज्ञता के लिए पहले से ही एक अपॉइंटमेंट बुक है।',

        // Shop
        'shop.title': 'कर्नाटक दुकान एवं वाणिज्यिक प्रतिष्ठान पंजीकरण',
        'shop.officer_review_notice': 'सूचना: स्व-घोषित विवरण (कर्मचारी संख्या और वाणिज्यिक क्षेत्र) की जांच नगर श्रम अधिकारी द्वारा की जाएगी। गलत घोषणा करने पर लाइसेंस रद्द हो सकता है।',
        'shop.check_btn': 'व्यापार लाइसेंस पात्रता जांचें',
        'shop.apply_btn': 'दुकान पंजीकरण जमा करें',
        'shop.field_shop_name': 'दुकान / प्रतिष्ठान का नाम',
        'shop.field_employee_count': 'कुल कर्मचारी संख्या',
        'shop.field_commercial_zone': 'नामित वाणिज्यिक क्षेत्र में स्थित है',
        'shop.prompt_shop_name': 'दुकान / प्रतिष्ठान का नाम',
        'shop.prompt_employee_count': 'कुल कर्मचारी संख्या',
        'shop.prompt_commercial_zone': 'नामित वाणिज्यिक क्षेत्र में स्थित है',

        // Notifications
        'notif.title_default': 'सूचना',
        'notif.type.APPOINTMENT_BOOKED': 'स्वास्थ्य नियुक्ति की पुष्टि',
        'notif.type.APPOINTMENT_CANCELLED': 'स्वास्थ्य नियुक्ति रद्द',
        'notif.type.DOCUMENTS_REQUESTED': 'दस्तावेज़ अपलोड करने का अनुरोध',
        'notif.type.APPLICATION_APPROVED': 'आवेदन स्वीकृत',
        'notif.type.APPLICATION_REJECTED': 'आवेदन अस्वीकृत',
        'notif.type.APPLICATION_STATUS': 'आवेदन स्थिति अद्यतन',
        'notif.type.OFFICER_REVIEW': 'अधिकारी समीक्षा निर्धारित',
        'notif.type.SYSTEM': 'प्रणाली सूचना',
        'notif.type.GENERAL': 'नागरिक सूचना',
        'voice.busy': 'आवाज़ सहायक अभी व्यस्त है। कृपया इसके बजाय अपना संदेश टाइप करें।',

        // Home Page
        'home.hero.tag': '🇮🇳 डिजिटल शासन पहल',
        'home.hero.headline': 'AI-संचालित नागरिक सेवाएँ और कल्याण योजना खोज',
        'home.hero.subtext': 'स्वचालित पात्रता जांच के साथ कन्नड़, हिंदी और अंग्रेजी में सरकारी योजनाएँ, छात्रवृत्ति, स्वास्थ्य क्लीनिक और व्यवसाय पंजीकरण प्राप्त करें।',
        'home.hero.cta_schemes': 'कल्याण योजनाएँ देखें →',
        'home.hero.cta_register': 'नागरिक के रूप में पंजीकरण करें',
        'home.hero.cta_dashboard': 'मेरा डैशबोर्ड',
        'home.stats.schemes_label': 'सक्रिय राज्य योजनाएँ',
        'home.stats.eligibility_label': 'सटीक पात्रता जांच',
        'home.stats.languages_label': 'समर्थित भाषाएँ',
        'home.stats.ocr_value': 'तत्काल',
        'home.stats.ocr_label': 'OCR दस्तावेज़ जांच',
        'home.domains.heading': 'लोक सेवा क्षेत्र',
        'home.domains.subtitle': 'अपना डिजिटल आवेदन शुरू करने के लिए नगरपालिका या कल्याण सेवा क्षेत्र चुनें',
        'home.domains.welfare.title': 'कल्याण योजना पहुँच',
        'home.domains.welfare.desc': 'प्रत्यक्ष लाभ अंतरण (DBT), महिलाओं के लिए वित्तीय सहायता और स्नातक बेरोजगारी भत्ता।',
        'home.domains.welfare.cta': 'योजनाएँ देखें →',
        'home.domains.healthcare.title': 'स्थानीय स्वास्थ्य सेवाएँ',
        'home.domains.healthcare.desc': 'नजदीकी प्राथमिक स्वास्थ्य केंद्र (PHC) और सरकार द्वारा सूचीबद्ध क्लीनिक खोजें।',
        'home.domains.healthcare.cta': 'स्वास्थ्य सेवा खोजें →',
        'home.domains.scholarship.title': 'छात्र छात्रवृत्ति सहायता',
        'home.domains.scholarship.desc': 'पोस्ट-मैट्रिक ट्यूशन शुल्क अनुदान, मेरिट सहायता और शैक्षिक वजीफा।',
        'home.domains.scholarship.cta': 'छात्रवृत्ति देखें →',
        'home.domains.shop.title': 'दुकान पंजीकरण',
        'home.domains.shop.desc': 'कर्नाटक दुकान एवं वाणिज्यिक प्रतिष्ठान अधिनियम के तहत वैधानिक पंजीकरण प्रमाणपत्र।',
        'home.domains.shop.cta': 'उद्यम पंजीकृत करें →',
        'home.domains.documents.title': 'दस्तावेज़ वॉल्ट',
        'home.domains.documents.desc': 'आधार, आय और जाति प्रमाणपत्रों के लिए स्वचालित OCR और पूर्व-सत्यापित भंडारण।',
        'home.domains.documents.cta': 'वॉल्ट खोलें →',
        'home.domains.officer.title': 'अधिकारी डेस्क',
        'home.domains.officer.desc': 'सत्यापन अधिकारियों के लिए फाइलों की समीक्षा और निर्णय दर्ज करने हेतु समर्पित पोर्टल।',
        'home.domains.officer.cta': 'अधिकारी लॉगिन →',
        'home.featured.heading': 'लोकप्रिय कल्याण कार्यक्रम',
        'home.featured.subtitle': 'चरण-दर-चरण मार्गदर्शन के साथ तत्काल डिजिटल आवेदन उपलब्ध है',
        'home.featured.view_all': 'सभी योजनाएँ देखें →',
        'home.featured.card_cta': 'विवरण देखें और आवेदन करें →',
    },
    kn: {
        'brand.title': 'ಜನಸೇವಾ AI',
        'brand.subtitle': 'ಏಕೀಕೃತ ನಾಗರಿಕ ಕಲ್ಯಾಣ ಮತ್ತು ಸಾರ್ವಜನಿಕ ಸೇವೆಗಳು',
        'portal.karnataka': 'ಕರ್ನಾಟಕ ಸರ್ಕಾರ • ಏಕೀಕೃತ ನಾಗರಿಕ ಕಲ್ಯಾಣ ಮತ್ತು ಸಾರ್ವಜನಿಕ ಸೇವೆಗಳು',
        'helpline': 'ಸಹಾಯವಾಣಿ: 1902 / 080-22220000',
        'nav.home': 'ಮುಖಪುಟ',
        'nav.schemes': 'ಕಲ್ಯಾಣ ಯೋಜನೆಗಳು',
        'nav.healthcare': 'ಆರೋಗ್ಯ ಸೇವೆ',
        'nav.shop': 'ಅಂಗಡಿ ನೋಂದಣಿ',
        'nav.dashboard': 'ಡ್ಯಾಶ್‌ಬೋರ್ಡ್',
        'nav.documents': 'ದಾಖಲೆಗಳ ಖಜಾನೆ',
        'nav.applications': 'ಅರ್ಜಿ ಪರಿಶೀಲನೆ',
        'nav.login': 'ಪ್ರವೇಶಿಸಿ',
        'nav.register': 'ನೋಂದಾಯಿಸಿ',
        'nav.officer_portal': 'ಅಧಿಕಾರಿ ಪೋರ್ಟಲ್ →',
        'nav.citizen_view': 'ನಾಗರಿಕ ಪೋರ್ಟಲ್ →',
        'nav.logout': 'ನಿರ್ಗಮಿಸಿ',
        'auth.login_title': 'ನಾಗರಿಕ ಲಾಗಿನ್',
        'auth.login_subtitle': 'ಸುರಕ್ಷಿತ OTP ಪಡೆಯಲು ನಿಮ್ಮ ನೋಂದಾಯಿತ ಮೊಬೈಲ್ ಸಂಖ್ಯೆ ನಮೂದಿಸಿ',
        'auth.phone_label': 'ಮೊಬೈಲ್ ಸಂಖ್ಯೆ',
        'auth.phone_placeholder': '10 ಅಂಕಿಗಳ ಮೊಬೈಲ್ ಸಂಖ್ಯೆ',
        'auth.send_otp': 'OTP ಕಳುಹಿಸಿ',
        'auth.otp_label': '6-ಅಂಕಿಗಳ OTP ನಮೂದಿಸಿ',
        'auth.otp_placeholder': '6 ಅಂಕಿಗಳ ಕೋಡ್',
        'auth.verify_otp': 'ಪರಿಶೀಲಿಸಿ ಮತ್ತು ಪ್ರವೇಶಿಸಿ',
        'auth.change_phone': 'ಸಂಖ್ಯೆ ಬದಲಾಯಿಸಿ',
        'auth.no_account': 'ಖಾತೆ ಇಲ್ಲವೇ?',
        'auth.register_here': 'ನಾಗರಿಕರಾಗಿ ನೋಂದಾಯಿಸಿ',
        'auth.register_title': 'ಹೊಸ ನಾಗರಿಕ ನೋಂದಣಿ',
        'auth.register_subtitle': 'ಸರ್ಕಾರಿ ಕಲ್ಯಾಣ ಯೋಜನೆಗಳನ್ನು ಪಡೆಯಲು ನಿಮ್ಮ ಪ್ರೊಫೈಲ್ ರಚಿಸಿ',
        'auth.name_label': 'ಪೂರ್ಣ ಹೆಸರು',
        'auth.dob_label': 'ಹುಟ್ಟಿದ ದಿನಾಂಕ',
        'auth.gender_label': 'ಲಿಂಗ',
        'auth.income_label': 'ವಾರ್ಷಿಕ ಆದಾಯ (₹)',
        'auth.caste_label': 'ವರ್ಗ / ಜಾತಿ',
        'auth.register_btn': 'ಪ್ರೊಫೈಲ್ ರಚಿಸಿ',
        'auth.already_account': 'ಈಗಾಗಲೇ ನೋಂದಾಯಿಸಿದ್ದೀರಾ?',
        'auth.sign_in_here': 'ಇಲ್ಲಿ ಪ್ರವೇಶಿಸಿ',
        'auth.officer_login_title': 'ಅಧಿಕಾರಿ ಲಾಗಿನ್',
        'auth.officer_name_label': 'ಅಧಿಕಾರಿಯ ಬಳಕೆದಾರ ಹೆಸರು',
        'auth.officer_password_label': 'ಪಾಸ್‌ವರ್ಡ್',
        'auth.officer_sign_in_btn': 'ಅಧಿಕಾರಿ ಡೆಸ್ಕ್‌ಗೆ ಪ್ರವೇಶಿಸಿ',
        'action.submit': 'ಸಲ್ಲಿಸಿ',
        'action.cancel': 'ರದ್ದುಮಾಡಿ',
        'action.retry': 'ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ',
        'action.filter': 'ಫಿಲ್ಟರ್',
        'action.search': 'ಹುಡುಕಿ',
        'action.view_details': 'ವಿವರ ನೋಡಿ',
        'action.apply_now': 'ಈಗಲೇ ಅರ್ಜಿ ಸಲ್ಲಿಸಿ',
        'action.upload': 'ದಾಖಲೆ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ',
        'action.approve': 'ಅನುಮೋದಿಸಿ',
        'action.reject': 'ತಿರಸ್ಕರಿಸಿ',
        'status.AUTO_APPROVED': 'ಸ್ವಯಂ ಅನುಮೋದಿತ',
        'status.APPROVED': 'ಅನುಮೋದಿತ',
        'status.OFFICER_REVIEW': 'ಅಧಿಕಾರಿ ಪರಿಶೀಲನೆ',
        'status.MISSING_DOCS': 'ದಾಖಲೆಗಳು ಬಾಕಿ',
        'status.REJECTED': 'ತಿರಸ್ಕೃತ',
        'status.SUBMITTED': 'ಸಲ್ಲಿಸಲಾಗಿದೆ',
        'status.DRAFT': 'ಕರಡು',
        'status.VERIFIED': 'ಪರಿಶೀಲಿಸಲಾಗಿದೆ',
        'status.NEEDS_REVIEW': 'ಪರಿಶೀಲನೆ ಅಗತ್ಯವಿದೆ',
        'status.PENDING': 'ಪ್ರಗತಿಯಲ್ಲಿದೆ',
        'status.SUPERSEDED': 'ಬದಲಾಯಿಸಲಾಗಿದೆ',
        'status.BOOKED': 'ಬುಕ್ ಮಾಡಲಾಗಿದೆ',
        'status.CANCELLED': 'ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ',
        'status.COMPLETED': 'ಪೂರ್ಣಗೊಂಡಿದೆ',
        'status.FAILED': 'ವಿಫಲವಾಗಿದೆ',
        'status.ACTIVE': 'ಸಕ್ರಿಯ',
        'status.ENDED': 'ಮುಕ್ತಾಯಗೊಂಡಿದೆ',
        'status.DONE': 'ಪೂರ್ಣಗೊಂಡಿದೆ',
        'status.DELIVERED': 'ತಲುಪಿಸಲಾಗಿದೆ',

        // Healthcare
        'health.search_title': 'ಹತ್ತಿರದ ಆರೋಗ್ಯ ಕೇಂದ್ರಗಳು ಮತ್ತು ಚಿಕಿತ್ಸಾಲಯಗಳನ್ನು ಹುಡುಕಿ',
        'health.search_btn': 'ಕೇಂದ್ರಗಳನ್ನು ಹುಡುಕಿ',
        'health.pincode_label': 'ಅಂಚೆ ಪಿನ್‌ಕೋಡ್',
        'health.specialty_label': 'ವೈದ್ಯಕೀಯ ವಿಭಾಗ',
        'health.all_specialties': 'ಎಲ್ಲಾ ವಿಭಾಗಗಳು',
        'health.spec_general': 'ಸಾಮಾನ್ಯ ಚಿಕಿತ್ಸೆ',
        'health.spec_pediatrics': 'ಮಕ್ಕಳ ಚಿಕಿತ್ಸೆ (ಶಿಶು ಆರೈಕೆ)',
        'health.spec_gynecology': 'ಸ್ತ್ರೀರೋಗ ಚಿಕಿತ್ಸೆ (ಮಹಿಳಾ ಆರೋಗ್ಯ)',
        'health.spec_dental': 'ದಂತ ಚಿಕಿತ್ಸೆ',
        'health.spec_eye': 'ನೇತ್ರ ಚಿಕಿತ್ಸೆ (ಕಣ್ಣಿನ ಆರೈಕೆ)',
        'health.tab_facilities': 'ಆರೋಗ್ಯ ಕೇಂದ್ರಗಳು ಮತ್ತು ಸ್ಲಾಟ್‌ಗಳು',
        'health.tab_appointments': 'ನನ್ನ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್‌ಗಳು',
        'health.book_slot': 'ಸ್ಲಾಟ್ ಬುಕ್ ಮಾಡಿ',
        'health.cancel_appointment': 'ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ರದ್ದುಮಾಡಿ',
        'health.two_hour_rule': 'ನಿಗದಿತ ಸಮಯಕ್ಕಿಂತ ಕನಿಷ್ಠ 2 ಗಂಟೆಗಳ ಮೊದಲು ಮಾತ್ರ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ರದ್ದುಗೊಳಿಸಬಹುದು.',
        'health.slot_full_msg': 'ಆಯ್ದ ಸ್ಲಾಟ್ ಭರ್ತಿಯಾಗಿದೆ. ದಯವಿಟ್ಟು ಕೆಳಗಿನ ಪರ್ಯಾಯ ಸ್ಲಾಟ್ ಆಯ್ಕೆಮಾಡಿ:',
        'health.duplicate_msg': 'ಈ ದಿನಾಂಕದಂದು ಈ ವಿಭಾಗದಲ್ಲಿ ನಿಮಗೆ ಈಗಾಗಲೇ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬುಕ್ ಆಗಿದೆ.',

        // Shop
        'shop.title': 'ಕರ್ನಾಟಕ ಅಂಗಡಿಗಳು ಮತ್ತು ವಾಣಿಜ್ಯ ಸಂಸ್ಥೆಗಳ ಕಾಯ್ದೆ ನೋಂದಣಿ',
        'shop.officer_review_notice': 'ಸೂಚನೆ: ಸ್ವಯಂ ಘೋಷಿತ ವಿವರಗಳನ್ನು (ನೌಕರರ ಸಂಖ್ಯೆ ಮತ್ತು ವಾಣಿಜ್ಯ ವಲಯ) ಪುರಸಭೆಯ ಕಾರ್ಮಿಕ ಅಧಿಕಾರಿಗಳು ಸ್ಥಳದಲ್ಲೇ ಪರಿಶೀಲಿಸುತ್ತಾರೆ. ತಪ್ಪು ಮಾಹಿತಿ ನೀಡಿದರೆ ಪರವಾನಗಿ ರದ್ದಾಗಬಹುದು.',
        'shop.check_btn': 'ವ್ಯಾಪಾರ ಪರವಾನಗಿ ಅರ್ಹತೆ ಪರಿಶೀಲಿಸಿ',
        'shop.apply_btn': 'ಅಂಗಡಿ ನೋಂದಣಿ ಸಲ್ಲಿಸಿ',
        'shop.field_shop_name': 'ಅಂಗಡಿ / ಸಂಸ್ಥೆಯ ಹೆಸರು',
        'shop.field_employee_count': 'ಒಟ್ಟು ನೌಕರರ ಸಂಖ್ಯೆ',
        'shop.field_commercial_zone': 'ನಿರ್ದಿಷ್ಟ ವಾಣಿಜ್ಯ ವಲಯದಲ್ಲಿದೆ',
        'shop.prompt_shop_name': 'ಅಂಗಡಿ / ಸಂಸ್ಥೆಯ ಹೆಸರು',
        'shop.prompt_employee_count': 'ಒಟ್ಟು ನೌಕರರ ಸಂಖ್ಯೆ',
        'shop.prompt_commercial_zone': 'ನಿರ್ದಿಷ್ಟ ವಾಣಿಜ್ಯ ವಲಯದಲ್ಲಿದೆ',

        // Notifications
        'notif.title_default': 'ಸೂಚನೆ',
        'notif.type.APPOINTMENT_BOOKED': 'ಆರೋಗ್ಯ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ದೃಢೀಕರಿಸಲಾಗಿದೆ',
        'notif.type.APPOINTMENT_CANCELLED': 'ಆರೋಗ್ಯ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ',
        'notif.type.DOCUMENTS_REQUESTED': 'ದಾಖಲೆ ಅಪ್‌ಲೋಡ್ ಮಾಡಲು ಕೋರಲಾಗಿದೆ',
        'notif.type.APPLICATION_APPROVED': 'ಅರ್ಜಿ ಅನುಮೋದಿಸಲಾಗಿದೆ',
        'notif.type.APPLICATION_REJECTED': 'ಅರ್ಜಿ ತಿರಸ್ಕರಿಸಲಾಗಿದೆ',
        'notif.type.APPLICATION_STATUS': 'ಅರ್ಜಿ ಸ್ಥಿತಿ ನವೀಕರಣ',
        'notif.type.OFFICER_REVIEW': 'ಅಧಿಕಾರಿ ಪರಿಶೀಲನೆ ನಿಗದಿಯಾಗಿದೆ',
        'notif.type.SYSTEM': 'ವ್ಯವಸ್ಥೆಯ ಅಧಿಸೂಚನೆ',
        'notif.type.GENERAL': 'ನಾಗರಿಕ ಸೂಚನೆ',
        'voice.busy': 'ಧ್ವನಿ ಸಹಾಯಕ ಪ್ರಸ್ತುತ ಕಾರ್ಯನಿರತವಾಗಿದೆ. ದಯವಿಟ್ಟು ಬದಲಾಗಿ ನಿಮ್ಮ ಸಂದೇಶವನ್ನು ಟೈಪ್ ಮಾಡಿ.',

        // Home Page
        'home.hero.tag': '🇮🇳 ಡಿಜಿಟಲ್ ಆಡಳಿತ ಉಪಕ್ರಮ',
        'home.hero.headline': 'AI-ಚಾಲಿತ ನಾಗರಿಕ ಸೇವೆಗಳು ಮತ್ತು ಕಲ್ಯಾಣ ಯೋಜನೆಗಳ ಅನ್ವೇಷಣೆ',
        'home.hero.subtext': 'ಸ್ವಯಂಚಾಲಿತ ಅರ್ಹತಾ ಪರಿಶೀಲನೆಯೊಂದಿಗೆ ಕನ್ನಡ, ಹಿಂದಿ ಮತ್ತು ಇಂಗ್ಲಿಷ್‌ನಲ್ಲಿ ಸರ್ಕಾರಿ ಯೋಜನೆಗಳು, ವಿದ್ಯಾರ್ಥಿವೇತನಗಳು, ಆರೋಗ್ಯ ಚಿಕಿತ್ಸಾಲಯಗಳು ಮತ್ತು ವ್ಯಾಪಾರ ನೋಂದಣಿಗಳನ್ನು ಪಡೆಯಿರಿ.',
        'home.hero.cta_schemes': 'ಕಲ್ಯಾಣ ಯೋಜನೆಗಳನ್ನು ಅನ್ವೇಷಿಸಿ →',
        'home.hero.cta_register': 'ನಾಗರಿಕರಾಗಿ ನೋಂದಾಯಿಸಿ',
        'home.hero.cta_dashboard': 'ನನ್ನ ಡ್ಯಾಶ್‌ಬೋರ್ಡ್',
        'home.stats.schemes_label': 'ಸಕ್ರಿಯ ರಾಜ್ಯ ಯೋಜನೆಗಳು',
        'home.stats.eligibility_label': 'ನಿಖರ ಅರ್ಹತಾ ಪರಿಶೀಲನೆ',
        'home.stats.languages_label': 'ಬೆಂಬಲಿತ ಭಾಷೆಗಳು',
        'home.stats.ocr_value': 'ತಕ್ಷಣ',
        'home.stats.ocr_label': 'OCR ದಾಖಲೆ ಪರಿಶೀಲನೆ',
        'home.domains.heading': 'ಸಾರ್ವಜನಿಕ ಸೇವಾ ವಿಭಾಗಗಳು',
        'home.domains.subtitle': 'ನಿಮ್ಮ ಡಿಜಿಟಲ್ ಅರ್ಜಿಯನ್ನು ಪ್ರಾರಂಭಿಸಲು ಪುರಸಭೆ ಅಥವಾ ಕಲ್ಯಾಣ ಸೇವಾ ವಿಭಾಗವನ್ನು ಆಯ್ಕೆಮಾಡಿ',
        'home.domains.welfare.title': 'ಕಲ್ಯಾಣ ಯೋಜನೆಗಳ ಪ್ರವೇಶ',
        'home.domains.welfare.desc': 'ನೇರ ನಗದು ವರ್ಗಾವಣೆ (DBT), ಮಹಿಳೆಯರಿಗೆ ಆರ್ಥಿಕ ನೆರವು ಮತ್ತು ಪದವೀಧರ ನಿರುದ್ಯೋಗ ಭತ್ಯೆಗಳು.',
        'home.domains.welfare.cta': 'ಯೋಜನೆಗಳನ್ನು ನೋಡಿ →',
        'home.domains.healthcare.title': 'ಸ್ಥಳೀಯ ಆರೋಗ್ಯ ಸೇವೆಗಳು',
        'home.domains.healthcare.desc': 'ಹತ್ತಿರದ ಪ್ರಾಥಮಿಕ ಆರೋಗ್ಯ ಕೇಂದ್ರಗಳು (PHC) ಮತ್ತು ಸರ್ಕಾರಿ ಮಾನ್ಯತೆ ಪಡೆದ ಕ್ಲಿನಿಕ್ಗಳನ್ನು ಹುಡುಕಿ.',
        'home.domains.healthcare.cta': 'ಆರೋಗ್ಯ ಸೇವೆ ಹುಡುಕಿ →',
        'home.domains.scholarship.title': 'ವಿದ್ಯಾರ್ಥಿ ವೇತನ ನೆರವು',
        'home.domains.scholarship.desc': 'ಮೆಟ್ರಿಕ್ ನಂತರದ ಬೋಧನಾ ಶುಲ್ಕ ಅನುದಾನ, ಪ್ರತಿಭಾ ಸಹಾಯ ಮತ್ತು ಶೈಕ್ಷಣಿಕ ವಿದ್ಯಾರ್ಥಿವೇತನ.',
        'home.domains.scholarship.cta': 'ವಿದ್ಯಾರ್ಥಿವೇತನ ನೋಡಿ →',
        'home.domains.shop.title': 'ಅಂಗಡಿ ನೋಂದಣಿ',
        'home.domains.shop.desc': 'ಕರ್ನಾಟಕ ಅಂಗಡಿಗಳು ಮತ್ತು ವಾಣಿಜ್ಯ ಸಂಸ್ಥೆಗಳ ಕಾಯ್ದೆಯಡಿ ಶಾಸನಬದ್ಧ ನೋಂದಣಿ ಪ್ರಮಾಣಪತ್ರ.',
        'home.domains.shop.cta': 'ಉದ್ಯಮ ನೋಂದಾಯಿಸಿ →',
        'home.domains.documents.title': 'ದಾಖಲೆ ಸಂಗ್ರಹ (ವಾಲ್ಟ್)',
        'home.domains.documents.desc': 'ಆಧಾರ್, ಆದಾಯ ಮತ್ತು ಜಾತಿ ಪ್ರಮಾಣಪತ್ರಗಳ ಸ್ವಯಂಚಾಲಿತ OCR ಮತ್ತು ಪೂರ್ವ-ಪರಿಶೀಲಿತ ಸಂಗ್ರಹಣೆ.',
        'home.domains.documents.cta': 'ವಾಲ್ಟ್ ಪ್ರವೇಶಿಸಿ →',
        'home.domains.officer.title': 'ಅಧಿಕಾರಿಗಳ ವಿಭಾಗ',
        'home.domains.officer.desc': 'ಪರಿಶೀಲನಾ ಅಧಿಕಾರಿಗಳು ಕಡತಗಳನ್ನು ಪರಿಶೀಲಿಸಲು ಮತ್ತು ನಿರ್ಧಾರಗಳನ್ನು ದಾಖಲಿಸಲು ಮೀಸಲಾದ ಪೋರ್ಟಲ್.',
        'home.domains.officer.cta': 'ಅಧಿಕಾರಿ ಲಾಗಿನ್ →',
        'home.featured.heading': 'ಜನಪ್ರಿಯ ಕಲ್ಯಾಣ ಕಾರ್ಯಕ್ರಮಗಳು',
        'home.featured.subtitle': 'ಹಂತ-ಹಂತದ ಮಾರ್ಗದರ್ಶನದೊಂದಿಗೆ ತಕ್ಷಣದ ಡಿಜಿಟಲ್ ಅರ್ಜಿ ಲಭ್ಯವಿದೆ',
        'home.featured.view_all': 'ಎಲ್ಲಾ ಯೋಜನೆಗಳನ್ನು ನೋಡಿ →',
        'home.featured.card_cta': 'ವಿವರಗಳನ್ನು ನೋಡಿ ಮತ್ತು ಅರ್ಜಿ ಸಲ್ಲಿಸಿ →',
    }
};

function normalizeLangCode(raw) {
    if (!raw || typeof raw !== 'string') return '';
    const base = raw.trim().toLowerCase().split('-')[0];
    return ['en', 'hi', 'kn'].includes(base) ? base : '';
}

/**
 * Get active language code ('en', 'hi', or 'kn')
 * Reads from localStorage first (for cross-page persistence), then sessionStorage.
 * @returns {'en' | 'hi' | 'kn'}
 */
export function getLanguage() {
    try {
        if (typeof localStorage !== 'undefined') {
            const stored = normalizeLangCode(localStorage.getItem(LANG_STORAGE_KEY));
            if (stored) return stored;
        }
    } catch {
        // ignore
    }
    try {
        if (typeof sessionStorage !== 'undefined') {
            const stored = normalizeLangCode(sessionStorage.getItem(LANG_STORAGE_KEY));
            if (stored) return stored;
        }
    } catch {
        // ignore
    }
    if (typeof document !== 'undefined' && document.documentElement) {
        const htmlLang = normalizeLangCode(document.documentElement.lang);
        if (htmlLang) return htmlLang;
    }
    return memoryLang || 'en';
}

/**
 * Set active language code and persist in localStorage and sessionStorage
 * @param {'en' | 'hi' | 'kn' | 'en-IN' | 'hi-IN' | 'kn-IN'} lang
 */
export function setLanguage(lang) {
    const normalized = normalizeLangCode(lang);
    if (!normalized) return;
    memoryLang = normalized;
    try {
        if (typeof localStorage !== 'undefined') {
            localStorage.setItem(LANG_STORAGE_KEY, normalized);
        }
    } catch {
        // ignore
    }
    try {
        if (typeof sessionStorage !== 'undefined') {
            sessionStorage.setItem(LANG_STORAGE_KEY, normalized);
        }
    } catch {
        // ignore
    }
    if (typeof document !== 'undefined' && document.documentElement) {
        document.documentElement.lang = normalized;
    }
    applyTranslations();
    if (typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('languagechange', { detail: { lang: normalized } }));
    }
}

/**
 * Translate a key with optional parameter interpolation
 * @param {string} key
 * @param {Record<string, string | number>} [params]
 * @returns {string}
 */
export function t(key, params = {}) {
    const lang = getLanguage();
    let text = translations[lang]?.[key] || translations['en']?.[key] || key;
    if (params) {
        for (const [k, v] of Object.entries(params)) {
            text = text.replace(new RegExp(`\\{${k}\\}`, 'g'), String(v));
        }
    }
    return text;
}

/**
 * Update DOM nodes with data-i18n attributes
 * @param {HTMLElement | Document} [root]
 */
export function applyTranslations(root = (typeof document !== 'undefined' ? document : null)) {
    if (!root || !root.querySelectorAll) return;
    const elements = root.querySelectorAll('[data-i18n]');
    elements.forEach(el => {
        const key = el.getAttribute('data-i18n');
        if (key) {
            el.textContent = t(key);
        }
    });

    const placeholders = root.querySelectorAll('[data-i18n-placeholder]');
    placeholders.forEach(el => {
        const key = el.getAttribute('data-i18n-placeholder');
        if (key) {
            el.setAttribute('placeholder', t(key));
        }
    });

    // Update active state on any language selector buttons on the page
    const lang = getLanguage();
    if (typeof document !== 'undefined' && document.querySelectorAll) {
        document.querySelectorAll('[data-lang-btn]').forEach(btn => {
            if (btn.getAttribute('data-lang-btn') === lang) {
                btn.classList.add('active');
            } else {
                btn.classList.remove('active');
            }
        });
    }
}

// Auto-bind language buttons if present in browser
if (typeof document !== 'undefined') {
    document.addEventListener('DOMContentLoaded', () => {
        document.querySelectorAll('[data-lang-btn]').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const lang = e.currentTarget.getAttribute('data-lang-btn');
                if (lang) {
                    setLanguage(lang);
                }
            });
        });
        applyTranslations();
    });
}
