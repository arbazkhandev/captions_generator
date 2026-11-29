import json
import re
from typing import Any, Callable, Dict, List, Optional
import requests

# Common spoken Urdu / Hinglish dictionary for fast, accurate offline conversion
URDU_LEXICON: Dict[str, str] = {
    "السلام": "Assalam",
    "علیکم": "o Alaikum",
    "سلام": "Salam",
    "دوستو": "dosto",
    "دوستوں": "doston",
    "دوست": "dost",
    "بھائی": "bhai",
    "بھائیوں": "bhaiyon",
    "یار": "yaar",
    "آج": "aaj",
    "کل": "kal",
    "پرسوں": "parson",
    "اب": "ab",
    "ابھی": "abhi",
    "پھر": "phir",
    "جب": "jab",
    "تب": "tab",
    "تک": "tak",
    "ہم": "hum",
    "ہمارا": "hamara",
    "ہماری": "hamari",
    "ہمارے": "hamare",
    "تم": "tum",
    "تمہارا": "tumhara",
    "تمہاری": "tumhari",
    "تمہارے": "tumhare",
    "آپ": "aap",
    "آپکا": "aapka",
    "آپکی": "aapki",
    "آپکے": "aapke",
    "میں": "main",
    "مجھے": "mujhe",
    "مجھ": "mujh",
    "میرا": "mera",
    "میری": "meri",
    "میرے": "mere",
    "وہ": "woh",
    "یہ": "yeh",
    "اس": "is",
    "ان": "un",
    "اسے": "use",
    "انہیں": "unhein",
    "انکو": "unko",
    "اسکو": "isko",
    "جس": "jis",
    "جن": "jin",
    "جو": "jo",
    "کون": "kaun",
    "کیا": "kya",
    "کیوں": "kyun",
    "کیونکہ": "kyunke",
    "کیسے": "kaise",
    "کیسی": "kaisi",
    "کیسا": "kaisa",
    "کب": "kab",
    "کہاں": "kahan",
    "کدھر": "kidhar",
    "کتنا": "kitna",
    "کتنی": "kitni",
    "کتنے": "kitne",
    "ہے": "hai",
    "ہیں": "hain",
    "ہوں": "hoon",
    "ہو": "ho",
    "تھا": "tha",
    "تھی": "thi",
    "تھے": "the",
    "تھیں": "thin",
    "گا": "ga",
    "گی": "gi",
    "گے": "ge",
    "ہوگا": "hoga",
    "ہوگی": "hogi",
    "ہونگے": "honge",
    "ہوں گے": "honge",
    "ہوتا": "hota",
    "ہوتی": "hoti",
    "ہوتے": "hote",
    "ہونا": "hona",
    "ہونے": "hone",
    "ہوگیا": "ho gaya",
    "ہوئی": "hui",
    "ہوئے": "hue",
    "ہوا": "hua",
    "کر": "kar",
    "کرو": "karo",
    "کریں": "karein",
    "کرتا": "karta",
    "کرتی": "karti",
    "کرتے": "karte",
    "کرنا": "karna",
    "کرنے": "karne",
    "کرنی": "karni",
    "کرکے": "karke",
    "کررہا": "kar raha",
    "کررہی": "kar rahi",
    "کررہے": "kar rahe",
    "کرونگا": "karunga",
    "کروں": "karun",
    "کرسکتے": "kar sakte",
    "کرسکتا": "kar sakta",
    "رہا": "raha",
    "رہی": "rahi",
    "رہے": "rahe",
    "رہنا": "rehna",
    "سکتا": "sakta",
    "سکتی": "sakti",
    "سکتے": "sakte",
    "سکتیں": "saktin",
    "چاہیے": "chahiye",
    "چاہتے": "chahte",
    "چاہتا": "chahta",
    "چاہتی": "chahti",
    "گیا": "gaya",
    "گئی": "gayi",
    "گئے": "gaye",
    "جا": "ja",
    "جاؤ": "jao",
    "جائیں": "jayein",
    "جانا": "jana",
    "جانے": "jane",
    "جاتا": "jata",
    "جاتی": "jati",
    "جاتے": "jate",
    "آ": "aa",
    "آؤ": "aao",
    "آئیں": "aayein",
    "آنا": "aana",
    "آنے": "aane",
    "آتا": "aata",
    "آتی": "aati",
    "آتے": "aate",
    "آیا": "aaya",
    "آئی": "aayi",
    "آئے": "aaye",
    "دیا": "diya",
    "دی": "di",
    "دے": "de",
    "دو": "do",
    "دیں": "dein",
    "دینا": "dena",
    "دیتا": "deta",
    "دیتی": "deti",
    "دیتے": "dete",
    "لیا": "liya",
    "لی": "li",
    "لے": "le",
    "لو": "lo",
    "لیں": "lein",
    "لینا": "lena",
    "لیتا": "leta",
    "لیتی": "leti",
    "لیتے": "lete",
    "دیکھ": "dekh",
    "دیکھو": "dekho",
    "دیکھیں": "dekhein",
    "دیکھنا": "dekhna",
    "دیکھنے": "dekhne",
    "دیکھا": "dekha",
    "دیکھی": "dekhi",
    "دیکھے": "dekhe",
    "سن": "sun",
    "سنو": "suno",
    "سنیں": "sunein",
    "سننا": "sunna",
    "سنا": "suna",
    "بتا": "bata",
    "بتاؤ": "batao",
    "بتائیں": "batayein",
    "بتاؤں": "bataun",
    "بتانا": "batana",
    "بتایا": "bataya",
    "بتائی": "batayi",
    "بتائے": "bataye",
    "بنا": "bana",
    "بناؤ": "banao",
    "بنائیں": "banayein",
    "بنانا": "banana",
    "بنانے": "banane",
    "بنایا": "banaya",
    "بناتے": "banate",
    "سمجھ": "samajh",
    "سمجھو": "samjho",
    "سمجھیں": "samjhein",
    "سمجھنا": "samajhna",
    "سمجھا": "samjha",
    "جانتے": "jaante",
    "جانتا": "jaanta",
    "جانتی": "jaanti",
    "جاننا": "jaanna",
    "سوچ": "soch",
    "سوچو": "socho",
    "سوچیں": "sochein",
    "سوچا": "socha",
    "بول": "bol",
    "بولو": "bolo",
    "بولیں": "bolein",
    "بولنا": "bolna",
    "بولا": "bola",
    "کہا": "kaha",
    "کہتے": "kehte",
    "کہتا": "kehta",
    "کہتی": "kehti",
    "کہنا": "kehna",
    "لکھ": "likh",
    "لکھو": "likho",
    "لکھیں": "likhein",
    "لکھنا": "likhna",
    "پڑھ": "parh",
    "پڑھو": "parho",
    "پڑھیں": "parhein",
    "پڑھنا": "parhna",
    "اور": "aur",
    "یا": "ya",
    "لیکن": "lekin",
    "مگر": "magar",
    "اگر": "agar",
    "تو": "toh",
    "بھی": "bhi",
    "ہی": "hi",
    "نہیں": "nahi",
    "نہ": "na",
    "مت": "mat",
    "ہاں": "haan",
    "جی": "ji",
    "بس": "bas",
    "صرف": "sirf",
    "ابھی": "abhi",
    "بہت": "bohat",
    "زیادہ": "zyada",
    "کم": "kam",
    "تھوڑا": "thora",
    "تھوڑی": "thori",
    "تھوڑے": "thore",
    "سب": "sab",
    "سارا": "saara",
    "ساری": "saari",
    "سارے": "saare",
    "کچھ": "kuch",
    "کوئی": "koi",
    "ہر": "har",
    "ایک": "ek",
    "دوسرا": "doosra",
    "دوسری": "doosri",
    "دوسرے": "doosre",
    "پہلا": "pehla",
    "پہلی": "pehli",
    "پہلے": "pehle",
    "آخری": "aakhri",
    "آخر": "aakhir",
    "بعد": "baad",
    "ساتھ": "saath",
    "پاس": "paas",
    "اندر": "andar",
    "باہر": "bahar",
    "اوپر": "upar",
    "نیچے": "neeche",
    "سامنے": "samne",
    "پیچھے": "peeche",
    "آگے": "aage",
    "درمیان": "darmiyan",
    "لیے": "liye",
    "لئے": "liye",
    "وجہ": "wajah",
    "طرح": "tarah",
    "طریقہ": "tareeqa",
    "طریقے": "tareeqe",
    "بارے": "baare",
    "بغیر": "baghair",
    "علاوہ": "ilawa",
    "اچھا": "acha",
    "اچھی": "achi",
    "اچھے": "ache",
    "بہترین": "behtareen",
    "زبردست": "zabardast",
    "کمال": "kamaal",
    "خوبصورت": "khoobsurat",
    "برا": "bura",
    "بری": "buri",
    "برے": "bure",
    "غلط": "ghalat",
    "صحیح": "sahi",
    "سچ": "sach",
    "جھوٹ": "jhooth",
    "بڑا": "bara",
    "بڑی": "bari",
    "بڑے": "bare",
    "چھوٹا": "chota",
    "چھوٹی": "choti",
    "چھوٹے": "chote",
    "نیا": "naya",
    "نئی": "nayi",
    "نئے": "naye",
    "پرانا": "purana",
    "پرانی": "purani",
    "پرانے": "purane",
    "آسان": "aasaan",
    "مشکل": "mushkil",
    "ضروری": "zaroori",
    "ضرور": "zaroor",
    "شاید": "shayad",
    "یقیناً": "yaqeenan",
    "بالکل": "bilkul",
    "واقعی": "waqai",
    "بات": "baat",
    "باتیں": "baatein",
    "کام": "kaam",
    "وقت": "waqt",
    "ٹائم": "time",
    "دن": "din",
    "رات": "raat",
    "صبح": "subah",
    "شام": "shaam",
    "سال": "saal",
    "مہینہ": "maheena",
    "مہینے": "maheene",
    "ہفتہ": "hafta",
    "ہفتے": "hafte",
    "لوگ": "log",
    "لوگوں": "logon",
    "انسان": "insaan",
    "آدمی": "aadmi",
    "عورت": "aurat",
    "بچہ": "bacha",
    "بچے": "bache",
    "گھر": "ghar",
    "شہر": "shehar",
    "ملک": "mulk",
    "دنیا": "duniya",
    "زندگی": "zindagi",
    "دل": "dil",
    "دماغ": "dimagh",
    "آنکھ": "aankh",
    "آنکھیں": "aankhein",
    "ہاتھ": "haath",
    "پانی": "paani",
    "کھانا": "khana",
    "پیسہ": "paisa",
    "پیسے": "paise",
    "روپے": "rupay",
    "مسئلہ": "masla",
    "مسائل": "masail",
    "حل": "hal",
    "جواب": "jawab",
    "سوال": "sawal",
    "معلومات": "maloomat",
    "خبر": "khabar",
    "خبریں": "khabrein",
    "کہانی": "kahani",
    "نام": "naam",
    "جگہ": "jagah",
    "چیز": "cheez",
    "چیزیں": "cheezein",
    "شروع": "shuru",
    "ختم": "khatam",
    "تیار": "taiyaar",
    "مدد": "madad",
    "کوشش": "koshish",
    "محنت": "mehnat",
    "کامیابی": "kamyabi",
    "کامیاب": "kamyab",
    "فائدہ": "faida",
    "نقصان": "nuqsan",
    "خطرہ": "khatra",
    "محبت": "mohabbat",
    "پیار": "pyaar",
    "خوشی": "khushi",
    "خوش": "khush",
    "غم": "gham",
    "غصہ": "ghussa",
    "خوف": "khauf",
    "ڈر": "dar",
    "امید": "umeed",
    "یقین": "yaqeen",
    "شکریہ": "shukriya",
    "مهربانی": "meharbani",
    "مہربانی": "meharbani",
    "معاف": "maaf",
    "پلیز": "please",
    "سوری": "sorry",
    "تھینکس": "thanks",
    "ویڈیو": "video",
    "ویڈیوز": "videos",
    "آڈیو": "audio",
    "وائس": "voice",
    "کیپشن": "caption",
    "کیپشنز": "captions",
    "چینل": "channel",
    "سبسکرائب": "subscribe",
    "لائک": "like",
    "شیئر": "share",
    "کمنٹ": "comment",
    "کمنٹس": "comments",
    "فالو": "follow",
    "نوٹیفکیشن": "notification",
    "بیل": "bell",
    "آئیکن": "icon",
    "لنک": "link",
    "ڈسکرپشن": "description",
    "موبائل": "mobile",
    "فون": "phone",
    "کمپیوٹر": "computer",
    "لیپ ٹاپ": "laptop",
    "انٹرنیٹ": "internet",
    "ایپ": "app",
    "ایپس": "apps",
    "سافٹ ویئر": "software",
    "پاکستان": "Pakistan",
    "انڈیا": "India",
    "بھارت": "Bharat",
    "لاہور": "Lahore",
    "کراچی": "Karachi",
    "اسلام": "Islam",
    "اردو": "Urdu",
    "ہندی": "Hindi",
    "انگلش": "English",
    "اللہ": "Allah",
    "خدا": "Khuda",
    "انشاءاللہ": "InshaAllah",
    "ماشاءاللہ": "MashaAllah",
    "الحمدللہ": "Alhamdulillah",
    "سبحان": "Subhan",
    "دو": "do",
    "تین": "teen",
    "چار": "chaar",
    "پانچ": "paanch",
    "چھ": "che",
    "سات": "saat",
    "آٹھ": "aath",
    "نو": "nau",
    "دس": "das",
    "سو": "sau",
    "ہزار": "hazaar",
    "لاکھ": "laakh",
    "کروڑ": "karor",
    "سیکنڈ": "second",
    "سیکنڈز": "seconds",
    "منٹ": "minute",
    "منٹس": "minutes",
    "گھنٹہ": "ghanta",
    "گھنٹے": "ghante",
    "کا": "ka",
    "کی": "ki",
    "کے": "ke",
    "کو": "ko",
    "سے": "se",
    "پر": "par",
    "پہ": "pe",
    "نے": "ne",
    "والا": "wala",
    "والی": "wali",
    "والے": "wale",
    "و": "o",
    "ایسا": "aisa",
    "ایسی": "aisi",
    "ایسے": "aise",
    "ویسا": "waisa",
    "ویسی": "waisi",
    "ویسے": "waise",
    "یہاں": "yahan",
    "وہاں": "wahan",
    "جہاں": "jahan",
    "ادھر": "idhar",
    "ادھر": "udhar",
    "بنا": "bina",
    "مطلب": "matlab",
    "یعنی": "yani",
    "مثلاً": "maslan",
    "جیسے": "jaise",
    "وغیرہ": "waghaira",
    "بلکہ": "balkay",
    "حالانکہ": "halankay",
    "چلو": "chalo",
    "چلیں": "chalein",
    "آئیے": "aaiye",
    "دیکھیے": "dekhiye",
    "سنیے": "suniye",
    "بتائیے": "bataiye",
    "کیجیے": "kijiye",
    "لیجیے": "lijiye",
    "دیجیے": "dijiye",
    "بھولنا": "bhoolna",
    "بھول": "bhool",
    "یاد": "yaad",
    "رکھنا": "rakhna",
    "رکھیں": "rakhein",
    "رکھو": "rakho",
    "لگا": "laga",
    "لگی": "lagi",
    "لگے": "lage",
    "لگتا": "lagta",
    "لگتی": "lagti",
    "لگتے": "lagte",
    "ملتا": "milta",
    "ملتی": "milti",
    "ملتے": "milte",
    "ملا": "mila",
    "ملی": "mili",
    "ملے": "mile",
    "ملنا": "milna",
    "پتا": "pata",
    "پتہ": "pata",
    "چلتا": "chalta",
    "چلتی": "chalti",
    "چلتے": "chalte",
    "چلا": "chala",
    "چلی": "chali",
    "چلے": "chale",
    "پورا": "poora",
    "پوری": "poori",
    "پورے": "poore",
    "مکمل": "mukammal",
    "خاص": "khaas",
    "عام": "aam",
    "اہم": "aham",
    "نہیں": "nahi",
    "کبھی": "kabhi",
    "ہمیشہ": "hamesha",
    "اکثر": "aksar",
    "فوراً": "fauran",
    "جلدی": "jaldi",
    "آہستہ": "aahista",
    "تاکہ": "taake",
    "جبکہ": "jabke",
    "پھر": "phir",
    "دوستو": "dosto",
    "خواتین": "khawateen",
    "حضرات": "hazraat",
}

# Urdu Perso-Arabic digrams (aspirated consonants)
URDU_DIGRAMS = {
    "بھ": "bh",
    "پھ": "ph",
    "تھ": "th",
    "ٹھ": "th",
    "جھ": "jh",
    "چھ": "ch",
    "دھ": "dh",
    "ڈھ": "dh",
    "ڑھ": "rh",
    "کھ": "kh",
    "گھ": "gh",
}

URDU_CHARS = {
    "آ": "aa",
    "ا": "a",
    "أ": "a",
    "إ": "i",
    "ب": "b",
    "پ": "p",
    "ت": "t",
    "ٹ": "t",
    "ث": "s",
    "ج": "j",
    "چ": "ch",
    "ح": "h",
    "خ": "kh",
    "د": "d",
    "ڈ": "d",
    "ذ": "z",
    "ر": "r",
    "ڑ": "r",
    "ز": "z",
    "ژ": "zh",
    "س": "s",
    "ش": "sh",
    "ص": "s",
    "ض": "z",
    "ط": "t",
    "ظ": "z",
    "ع": "a",
    "غ": "gh",
    "ف": "f",
    "ق": "q",
    "ک": "k",
    "گ": "g",
    "ل": "l",
    "م": "m",
    "ن": "n",
    "ں": "n",
    "و": "o",
    "ؤ": "o",
    "ہ": "h",
    "ھ": "h",
    "ۂ": "e",
    "ۃ": "t",
    "ء": "",
    "ی": "i",
    "ئ": "i",
    "ے": "e",
    "ٰ": "a",
    "َ": "a",
    "ِ": "i",
    "ُ": "u",
    "ّ": "",
    "ْ": "",
    "ً": "an",
    "۔": ".",
    "،": ",",
    "؟": "?",
    "۰": "0",
    "۱": "1",
    "۲": "2",
    "۳": "3",
    "۴": "4",
    "۵": "5",
    "۶": "6",
    "۷": "7",
    "۸": "8",
    "۹": "9",
}

DEVANAGARI_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h",
    "क़": "q", "ख़": "kh", "ग़": "gh", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f",
}

DEVANAGARI_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऋ": "ri",
}

DEVANAGARI_MATRAS = {
    "ा": "aa", "ि": "i", "ी": "i", "ु": "u", "ू": "u",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "्": "",
    "ं": "n", "ँ": "n", "ः": "h", "़": "",
}


def _devanagari_to_roman(word: str) -> str:
    out = []
    i = 0
    n = len(word)
    while i < n:
        ch = word[i]
        # Check nukta combo
        if i + 1 < n and word[i + 1] == "़" and (ch + "़") in DEVANAGARI_CONSONANTS:
            cons = DEVANAGARI_CONSONANTS[ch + "़"]
            i += 2
        elif ch in DEVANAGARI_CONSONANTS:
            cons = DEVANAGARI_CONSONANTS[ch]
            i += 1
        elif ch in DEVANAGARI_VOWELS:
            out.append(DEVANAGARI_VOWELS[ch])
            i += 1
            continue
        elif ch in DEVANAGARI_MATRAS:
            out.append(DEVANAGARI_MATRAS[ch])
            i += 1
            continue
        elif ch == "।":
            out.append(".")
            i += 1
            continue
        else:
            out.append(ch)
            i += 1
            continue

        # Handle consonant inherent 'a'
        if i < n and word[i] in DEVANAGARI_MATRAS:
            matra = word[i]
            out.append(cons + DEVANAGARI_MATRAS[matra])
            i += 1
        elif i < n and (word[i] in DEVANAGARI_CONSONANTS or word[i] in DEVANAGARI_VOWELS):
            out.append(cons + "a")
        else:
            out.append(cons)
    return "".join(out)


def _urdu_phonetic_to_roman(word: str) -> str:
    # Strip zero-width joiners/non-joiners and Arabic diacritics if not mapped
    cleaned = word.replace("\u200c", "").replace("\u200d", "")
    out: List[str] = []
    i = 0
    n = len(cleaned)
    vowels = set("aeiou")

    while i < n:
        if i + 1 < n and cleaned[i : i + 2] in URDU_DIGRAMS:
            token = URDU_DIGRAMS[cleaned[i : i + 2]]
            i += 2
        else:
            ch = cleaned[i]
            if ch == "ا":
                if i == 0:
                    token = "a"
                else:
                    token = "aa"
            elif ch == "و":
                if i == 0:
                    token = "w"
                elif i == n - 1:
                    token = "o"
                else:
                    token = "o"
            elif ch == "ی":
                if i == 0:
                    token = "y"
                elif i == n - 1:
                    token = "i"
                else:
                    token = "i"
            elif ch == "ہ":
                if i == n - 1 and n > 2:
                    token = "a"
                else:
                    token = "h"
            elif ch == "ع":
                token = "a" if i == 0 else "a"
            else:
                token = URDU_CHARS.get(ch, ch)
            i += 1

        if not token:
            continue

        # Insert subtle 'a' between consecutive non-vowel consonants inside word
        if (
            out
            and out[-1][-1] not in vowels
            and token[0] not in vowels
            and token not in ("n", "h", ".", ",", "?", "!")
            and len(out) >= 1
            and i < n
        ):
            # Avoid breaking common clusters
            prev = out[-1]
            if prev not in ("s", "k", "p", "t", "b", "g", "c", "d", "f"):
                out.append("a")
            elif len(out) >= 2 and out[-2][-1] not in vowels:
                out.append("a")

        out.append(token)

    result = "".join(out)
    # Collapse awkward triple vowels
    result = re.sub(r"a{3,}", "aa", result)
    result = re.sub(r"i{2,}", "ee", result)
    return result


def offline_word_to_roman(raw_word: str) -> str:
    """Convert a single Urdu, Hindi (Devanagari), or Latin token into Roman Urdu / Hinglish."""
    text = raw_word.strip()
    if not text:
        return ""

    # Preserve leading/trailing punctuation
    m = re.match(r"^([\"'(\[{]*)(.*?)([\"')\]}.,!?،۔؟]*)$", text)
    prefix, core, suffix = (m.group(1), m.group(2), m.group(3)) if m else ("", text, "")
    suffix = suffix.replace("،", ",").replace("۔", ".").replace("؟", "?")

    if not core:
        return prefix + suffix

    # Normalize Arabic/Urdu variants (Yeh, Heh, Kaf)
    norm = (
        core.replace("ي", "ی")
        .replace("ى", "ی")
        .replace("ك", "ک")
        .replace("ه", "ہ")
        .replace("ة", "ہ")
        .replace("أ", "ا")
        .replace("إ", "ا")
    )

    # Already Latin/English/numbers
    if re.fullmatch(r"[A-Za-z0-9'_-]+", norm):
        return prefix + norm + suffix

    # Exact lexicon lookup
    if norm in URDU_LEXICON:
        return prefix + URDU_LEXICON[norm] + suffix

    # Check Devanagari script
    if any("\u0900" <= c <= "\u097f" for c in norm):
        roman = _devanagari_to_roman(norm)
        return prefix + roman + suffix

    # Check Arabic/Urdu script
    if any("\u0600" <= c <= "\u06ff" for c in norm):
        roman = _urdu_phonetic_to_roman(norm)
        return prefix + roman + suffix

    return prefix + core + suffix


def _extract_json_object(text: str) -> Optional[Dict[str, Any]]:
    text = text.strip()
    # Try direct parse
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass

    # Try fenced code block or first { ... }
    m = re.search(r"\{[\s\S]*\}", text)
    if m:
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def transliterate_words(
    words: List[Dict[str, Any]],
    cfg: Dict[str, Any],
    on_status: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """
    Convert Whisper words (Urdu/Hindi/English) to Roman Urdu / Hinglish
    while preserving 1-to-1 word index alignment and exact timestamps.
    """
    if not words:
        return {"words": [], "method": "none"}

    use_ai = bool(cfg.get("use_ai_transliteration", True))
    api_base = (cfg.get("api_base_url") or "").rstrip("/")
    api_key = (cfg.get("api_key") or "").strip()
    api_model = (cfg.get("api_model") or "deepseek-v4.1-flash").strip()

    ai_used = False
    ai_error = None
    mapped_texts: Dict[int, str] = {}

    if use_ai and api_base and api_key:
        if on_status:
            on_status(f"Converting {len(words)} words to natural Hinglish via {api_model}...")

        batch_size = 120
        try:
            for start_idx in range(0, len(words), batch_size):
                batch = words[start_idx : start_idx + batch_size]
                numbered_lines = "\n".join(
                    f"{start_idx + offset}: {w['raw']}" for offset, w in enumerate(batch)
                )
                prompt = (
                    "You are an expert Pakistani/Indian Urdu & Hinglish subtitle editor.\n"
                    "Convert every numbered spoken word below from Urdu/Hindi/mixed script into clean, "
                    "natural **Roman Urdu / Hinglish** (Latin alphabet) as used in modern Instagram Reels, "
                    "YouTube Shorts, and TikTok captions.\n\n"
                    "CRITICAL RULES:\n"
                    "1. Return ONLY a valid JSON object mapping each exact integer index key (as string, e.g. \"0\", \"1\") to its single corresponding Hinglish word.\n"
                    "2. STRICT 1-TO-1 ALIGNMENT: Every input index MUST appear in your JSON output. NEVER skip, merge, or drop an index, because each index is locked to an exact audio timestamp.\n"
                    "3. Natural spelling examples: آج->aaj, ہم->hum, بات->baat, کریں->karein, گے->ge, کیونکہ->kyunke, ویڈیو->video, سبسکرائب->subscribe, السلام->Assalam, علیکم->Alaikum, بہت->bohat, اچھا->acha, نہیں->nahi.\n"
                    "4. Keep English words in proper English spelling (e.g. 'video', 'app', 'channel', 'comment').\n"
                    "5. If speech-to-text slightly misheard an Urdu word, fix the spelling from sentence context while keeping the word at that exact index.\n"
                    "6. Keep punctuation minimal and natural (strip unnecessary commas/periods unless helpful).\n\n"
                    f"WORDS:\n{numbered_lines}"
                )

                resp = requests.post(
                    f"{api_base}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": api_model,
                        "temperature": 0.1,
                        "messages": [
                            {
                                "role": "system",
                                "content": "Output strictly valid JSON mapping string indices to Roman Urdu / Hinglish words.",
                            },
                            {"role": "user", "content": prompt},
                        ],
                    },
                    timeout=35,
                )
                if resp.status_code != 200:
                    raise RuntimeError(f"API HTTP {resp.status_code}: {resp.text[:200]}")

                payload = resp.json()
                content = payload["choices"][0]["message"]["content"]
                parsed = _extract_json_object(content)
                if not parsed:
                    raise RuntimeError("API did not return valid JSON mapping")

                for k, v in parsed.items():
                    try:
                        idx = int(str(k).strip())
                        val = str(v).strip()
                        if val:
                            mapped_texts[idx] = val
                    except ValueError:
                        continue
            ai_used = len(mapped_texts) > 0
        except Exception as exc:
            ai_error = str(exc)
            ai_used = False

    # Build final word list, falling back per-word to offline transliterator if needed
    result_words: List[Dict[str, Any]] = []
    for idx, w in enumerate(words):
        text = mapped_texts.get(idx)
        if not text:
            text = offline_word_to_roman(w["raw"])
        result_words.append(
            {
                "id": idx,
                "raw": w["raw"],
                "text": text or w["raw"],
                "start": round(float(w["start"]), 3),
                "end": round(float(w["end"]), 3),
            }
        )

    method = "routeapi" if ai_used else "offline_fallback"
    return {
        "words": result_words,
        "method": method,
        "ai_error": ai_error,
    }
