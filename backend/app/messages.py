"""Server messages in the language of the screen.

Business errors are written once (mostly in Roman Urdu, some in English) at the place where they are raised.
The browser sends the chosen language in the X-Lang header ('en', 'ur' or 'roman') and `translate` swaps the
message for the matching text. Unknown messages come back unchanged, so a missing entry never breaks a request;
tests/test_messages.py makes sure no message raised in the code base is forgotten.

Each entry is (english, urdu, roman). `None` as the roman text means "the original is already Roman Urdu".
New messages from other modules go into EXTRA (same shape) so this file stays the single lookup."""
import re
from contextvars import ContextVar
from typing import Any, Optional

LANGS = ("en", "ur", "roman")

# ---- exact messages: original -> (en, ur, roman)
CATALOGUE: dict[str, tuple] = {
    # galla
    "Shuru ka cash manfi nahi ho sakta.": ("Starting cash cannot be negative.", "ابتدائی کیش منفی نہیں ہو سکتا۔", None),
    "Shuru ka cash pehle se darj hai. Badalna ho to 'change' chunein.": ("Starting cash is already saved. Choose 'change' to edit it.", "ابتدائی کیش پہلے سے درج ہے۔ بدلنا ہو تو 'تبدیل' کا انتخاب کریں۔", None),
    "Shuru ka cash batayein (pehli dafa galla khol rahe hain).": ("Enter the starting cash (you are opening the cash box for the first time).", "ابتدائی کیش بتائیں (آپ پہلی بار گلہ کھول رہے ہیں)۔", None),
    "Is din ka galla pehle se khula hai.": ("The cash box for this day is already open.", "اس دن کا گلہ پہلے سے کھلا ہے۔", None),
    "Is din ka galla abhi khula nahi. Pehle shuru ka cash darj karein.": ("The cash box for this day is not open yet. Enter the starting cash first.", "اس دن کا گلہ ابھی کھلا نہیں۔ پہلے ابتدائی کیش درج کریں۔", None),
    "Galla pehle se band hai.": ("The cash box is already closed.", "گلہ پہلے سے بند ہے۔", None),
    # main: sign-in and account
    "Login dobara karein.": ("Please sign in again.", "دوبارہ لاگ اِن کریں۔", None),
    "Yeh account band hai.": ("This account is disabled.", "یہ اکاؤنٹ بند ہے۔", None),
    "Sirf admin ke liye.": ("For admins only.", "صرف ایڈمن کے لیے۔", None),
    "Login ID ya password ghalat hai.": ("Wrong login ID or password.", "لاگ اِن آئی ڈی یا پاس ورڈ غلط ہے۔", None),
    "Idempotency-Key sahi nahi.": ("The request key is not valid.", "درخواست کی کلید درست نہیں۔", None),
    "Yeh request abhi chal rahi hai, thori der baad dekhein.": ("This request is still being processed. Please check again in a moment.", "یہ درخواست ابھی چل رہی ہے، تھوڑی دیر بعد دیکھیں۔", None),
    "Yeh login ID pehle se maujood hai.": ("This login ID already exists.", "یہ لاگ اِن آئی ڈی پہلے سے موجود ہے۔", None),
    "Dukaan nahi mili.": ("Shop not found.", "دکان نہیں ملی۔", None),
    "Is mahine ki voice entries khatam. Haath se entry chalti rahegi, ya plan upgrade karein.": ("This month's voice entries are used up. You can keep adding entries by hand, or upgrade your plan.", "اس مہینے کی وائس انٹریاں ختم ہو گئیں۔ ہاتھ سے انٹری جاری رہے گی، یا پلان اپ گریڈ کریں۔", None),
    "Audio 10 MB se bara hai.": ("The audio is larger than 10 MB.", "آڈیو 10 ایم بی سے بڑی ہے۔", None),
    "Audio khali hai.": ("The audio is empty.", "آڈیو خالی ہے۔", None),
    "Awaz likhne wali service abhi available nahi. Likh kar try karein.": ("The speech-to-text service is not available right now. Please type instead.", "آواز کو لکھنے والی سروس ابھی دستیاب نہیں۔ لکھ کر کوشش کریں۔", None),
    "Sale nahi mili.": ("Sale not found.", "سیل نہیں ملی۔", None),
    "Aisa export nahi.": ("No such export.", "ایسی ایکسپورٹ موجود نہیں۔", None),
    "Maujooda password ghalat hai.": ("The current password is wrong.", "موجودہ پاس ورڈ غلط ہے۔", None),
    "Password ghalat hai.": ("The password is wrong.", "پاس ورڈ غلط ہے۔", None),
    "Yeh number pehle se kisi aur account par hai.": ("This number is already used by another account.", "یہ نمبر پہلے سے کسی اور اکاؤنٹ پر ہے۔", None),
    "Yeh plan chuna nahi ja sakta.": ("This plan cannot be chosen.", "یہ پلان منتخب نہیں کیا جا سکتا۔", None),
    "approve ya reject": ("Choose approve or reject.", "منظور یا مسترد کا انتخاب کریں۔", None),
    "Request nahi mili.": ("Request not found.", "درخواست نہیں ملی۔", None),
    # recurring expenses
    "Yeh mahana kharcha nahi mila.": ("This monthly expense was not found.", "یہ ماہانہ خرچہ نہیں ملا۔", None),
    "Kharche ki qism theek nahi.": ("The expense category is not valid.", "خرچے کی قسم درست نہیں۔", None),
    "Din 1 se 31 ke beech hona chahiye.": ("The day must be between 1 and 31.", "دن 1 سے 31 کے درمیان ہونا چاہیے۔", None),
    "Tay shuda raqam batayein.": ("Enter the fixed amount.", "طے شدہ رقم بتائیں۔", None),
    "Raqam ka tareeqa 'fixed' ya 'ask' ho sakta hai.": ("The amount mode can be 'fixed' or 'ask'.", "رقم کا طریقہ 'مقررہ' یا 'پوچھیں' ہو سکتا ہے۔", None),
    "Is mahine ka yeh kharcha pehle se darj hai.": ("This expense is already recorded for this month.", "اس مہینے کا یہ خرچہ پہلے سے درج ہے۔", None),
    "Is mahine ki raqam batayein.": ("Enter this month's amount.", "اس مہینے کی رقم بتائیں۔", None),
    # reports
    "Tareekh YYYY-MM-DD mein likhein.": ("Write the date as YYYY-MM-DD.", "تاریخ YYYY-MM-DD میں لکھیں۔", None),
    "Shuru ki tareekh aakhri tareekh se pehle honi chahiye.": ("The start date must be before the end date.", "شروع کی تاریخ آخری تاریخ سے پہلے ہونی چاہیے۔", None),
    "Ek saal se zyada ki range nahi.": ("The range cannot be longer than one year.", "ایک سال سے زیادہ کی مدت نہیں ہو سکتی۔", None),
    # returns
    "Yeh sale pehle hi wapas ho chuki hai.": ("This sale has already been returned.", "یہ سیل پہلے ہی واپس ہو چکی ہے۔", None),
    # stock
    "Item nahi mila.": ("Item not found.", "آئٹم نہیں ملا۔", None),
    "Qeemat, lagat ya kam stock ki had batayein.": ("Enter a price, a cost or a low-stock limit.", "قیمت، لاگت یا کم اسٹاک کی حد بتائیں۔", None),
    "Bechne ki qeemat zero se zyada honi chahiye.": ("The selling price must be more than zero.", "بیچنے کی قیمت صفر سے زیادہ ہونی چاہیے۔", None),
    "Lagat manfi nahi ho sakti.": ("The cost cannot be negative.", "لاگت منفی نہیں ہو سکتی۔", None),
    "Kam stock ki had manfi nahi ho sakti.": ("The low-stock limit cannot be negative.", "کم اسٹاک کی حد منفی نہیں ہو سکتی۔", None),
    "Tareeqa 'percent' ya 'set' ho sakta hai.": ("The method can be 'percent' or 'set'.", "طریقہ 'فیصد' یا 'مقرر' ہو سکتا ہے۔", None),
    "Percent -90 se 500 ke beech hona chahiye.": ("The percent must be between -90 and 500.", "فیصد -90 اور 500 کے درمیان ہونا چاہیے۔", None),
    "Qeemat zero se zyada honi chahiye.": ("The price must be more than zero.", "قیمت صفر سے زیادہ ہونی چاہیے۔", None),
    "Koi item nahi mila.": ("No items found.", "کوئی آئٹم نہیں ملا۔", None),
    "Tabdeeli zero nahi ho sakti.": ("The change cannot be zero.", "تبدیلی صفر نہیں ہو سکتی۔", None),
    "Stock manfi nahi ho sakta (kisi aur tabdeeli ke baad stock badal gaya).": ("Stock cannot go below zero (the stock changed after another update).", "اسٹاک منفی نہیں ہو سکتا (کسی اور تبدیلی کے بعد اسٹاک بدل گیا)۔", None),
    # stock value
    "Tareekh theek nahi.": ("The date is not valid.", "تاریخ درست نہیں۔", None),
    "Aanay wali tareekh darj nahi ho sakti.": ("A future date cannot be recorded.", "آنے والی تاریخ درج نہیں ہو سکتی۔", None),
    "Raqam manfi nahi ho sakti.": ("The amount cannot be negative.", "رقم منفی نہیں ہو سکتی۔", None),
    "Record nahi mila.": ("Record not found.", "ریکارڈ نہیں ملا۔", None),
    # suppliers
    "Supplier ka naam likhein.": ("Enter the supplier's name.", "سپلائر کا نام لکھیں۔", None),
    "Qism 'bill' ya 'payment' ho sakti hai.": ("The type can be 'bill' or 'payment'.", "قسم 'بل' یا 'ادائیگی' ہو سکتی ہے۔", None),
    "Raqam zero se zyada honi chahiye.": ("The amount must be more than zero.", "رقم صفر سے زیادہ ہونی چاہیے۔", None),
    # tools (sales, customers, udhaar)
    "Customer ka naam ya ID batayein.": ("Enter the customer's name or ID.", "کسٹمر کا نام یا آئی ڈی بتائیں۔", None),
    "Udhaar ke liye customer ka naam zaroori hai.": ("A customer name is required for credit.", "ادھار کے لیے کسٹمر کا نام ضروری ہے۔", None),
    "Paid raqam total se zyada nahi ho sakti.": ("The paid amount cannot be more than the total.", "ادا کی گئی رقم کل سے زیادہ نہیں ہو سکتی۔", None),
    "Cash sale mein poori raqam leni hoti hai. Baqi ho to 'credit' chunein.": ("A cash sale must be paid in full. If something is left over, choose 'credit'.", "نقد فروخت میں پوری رقم لینی ہوتی ہے۔ کچھ باقی ہو تو 'ادھار' منتخب کریں۔", None),
    "Naya item banane ke liye sale price zaroori hai.": ("A sale price is needed to create a new item.", "نیا آئٹم بنانے کے لیے فروخت کی قیمت ضروری ہے۔", None),
    "Naye customer ka mobile number zaroori hai (sirf ek baar liya jata hai).": ("A mobile number is required for a new customer (it is asked only once).", "نئے کسٹمر کا موبائل نمبر ضروری ہے (صرف ایک بار لیا جاتا ہے)۔", None),
    "Naya mobile number batayein.": ("Enter the new mobile number.", "نیا موبائل نمبر بتائیں۔", None),
    "Nayi limit batayein.": ("Enter the new limit.", "نئی حد بتائیں۔", None),
    "Wasooli ki raqam batayein.": ("Enter the amount recovered.", "وصولی کی رقم بتائیں۔", None),
    # voice agent
    "Awaz samajh nahi aayi. Dobara bolein.": ("I could not understand the voice. Please speak again.", "آواز سمجھ نہیں آئی۔ دوبارہ بولیں۔", None),
    "AI ka jawab samajh nahi aaya. Dobara koshish karein.": ("The AI answer could not be understood. Please try again.", "اے آئی کا جواب سمجھ نہیں آیا۔ دوبارہ کوشش کریں۔", None),
    "AI ne arguments nahi diye.": ("The AI did not return the details.", "اے آئی نے تفصیلات نہیں دیں۔", None),
    "Yeh dukaan ka kaam nahi hai.": ("This is not a shop task.", "یہ دکان کا کام نہیں ہے۔", None),
    "Yeh kaam voice se nahi ho sakta.": ("This cannot be done by voice.", "یہ کام وائس سے نہیں ہو سکتا۔", None),
    # English originals
    "Please confirm your e-mail address first.": ("Please confirm your e-mail address first.", "پہلے اپنے ای میل ایڈریس کی تصدیق کریں۔", "Pehle apne e-mail address ki tasdeeq karein."),
    "Please accept the Terms and the Privacy Policy.": ("Please accept the Terms and the Privacy Policy.", "براہِ کرم شرائط اور پرائیویسی پالیسی قبول کریں۔", "Barah-e-karam Terms aur Privacy Policy qabool karein."),
    "Too many new accounts from this connection. Try again in an hour.": ("Too many new accounts from this connection. Try again in an hour.", "اس کنکشن سے بہت زیادہ نئے اکاؤنٹ بن چکے ہیں۔ ایک گھنٹے بعد دوبارہ کوشش کریں۔", "Is connection se bohat zyada naye account ban chuke hain. Aik ghante baad dobara koshish karein."),
    "Enter a valid mobile number.": ("Enter a valid mobile number.", "درست موبائل نمبر لکھیں۔", "Sahi mobile number likhein."),
    "Enter a valid e-mail address.": ("Enter a valid e-mail address.", "درست ای میل ایڈریس لکھیں۔", "Sahi e-mail address likhein."),
    "This link is not valid or has expired. Ask for a new one from the app.": ("This link is not valid or has expired. Ask for a new one from the app.", "یہ لنک درست نہیں یا ختم ہو چکا ہے۔ ایپ سے نیا لنک منگوائیں۔", "Yeh link sahi nahi ya khatam ho chuka hai. App se naya link mangwayein."),
    "This link is not valid or has expired. Ask for a new one.": ("This link is not valid or has expired. Ask for a new one.", "یہ لنک درست نہیں یا ختم ہو چکا ہے۔ نیا لنک منگوائیں۔", "Yeh link sahi nahi ya khatam ho chuka hai. Naya link mangwayein."),
    "Please wait a minute before asking for another e-mail.": ("Please wait a minute before asking for another e-mail.", "دوسری ای میل منگوانے سے پہلے ایک منٹ انتظار کریں۔", "Doosri e-mail mangwane se pehle aik minute intezar karein."),
    "Too many requests. Try again in a few minutes.": ("Too many requests. Try again in a few minutes.", "بہت زیادہ درخواستیں۔ چند منٹ بعد دوبارہ کوشش کریں۔", "Bohat zyada requests. Chand minute baad dobara koshish karein."),
    "An account with this mobile number already exists. Sign in instead.": ("An account with this mobile number already exists. Sign in instead.", "اس موبائل نمبر سے اکاؤنٹ پہلے سے موجود ہے۔ اس کے بجائے لاگ اِن کریں۔", "Is mobile number se account pehle se maujood hai. Is ki jagah sign in karein."),
    "An account with this e-mail already exists. Sign in instead.": ("An account with this e-mail already exists. Sign in instead.", "اس ای میل سے اکاؤنٹ پہلے سے موجود ہے۔ اس کے بجائے لاگ اِن کریں۔", "Is e-mail se account pehle se maujood hai. Is ki jagah sign in karein."),
    "An account with this mobile number or e-mail already exists. Sign in instead.": ("An account with this mobile number or e-mail already exists. Sign in instead.", "اس موبائل نمبر یا ای میل سے اکاؤنٹ پہلے سے موجود ہے۔ اس کے بجائے لاگ اِن کریں۔", "Is mobile number ya e-mail se account pehle se maujood hai. Is ki jagah sign in karein."),
    "An account with this e-mail already exists.": ("An account with this e-mail already exists.", "اس ای میل سے اکاؤنٹ پہلے سے موجود ہے۔", "Is e-mail se account pehle se maujood hai."),
    "Too many downloads. Try again in an hour.": ("Too many downloads. Try again in an hour.", "بہت زیادہ ڈاؤن لوڈ۔ ایک گھنٹے بعد دوبارہ کوشش کریں۔", "Bohat zyada downloads. Aik ghante baad dobara koshish karein."),
    "The admin account cannot be deleted here.": ("The admin account cannot be deleted here.", "ایڈمن اکاؤنٹ یہاں سے حذف نہیں ہو سکتا۔", "Admin account yahan se delete nahi ho sakta."),
    "Type DELETE to confirm.": ("Type DELETE to confirm.", "تصدیق کے لیے DELETE لکھیں۔", "Tasdeeq ke liye DELETE likhein."),
    "This is already your e-mail.": ("This is already your e-mail.", "یہ پہلے ہی آپ کی ای میل ہے۔", "Yeh pehle hi aap ki e-mail hai."),
    "Too many changes. Try again later.": ("Too many changes. Try again later.", "بہت زیادہ تبدیلیاں۔ بعد میں دوبارہ کوشش کریں۔", "Bohat zyada tabdeeliyan. Baad mein dobara koshish karein."),
    "Thank you. Please send more tomorrow.": ("Thank you. Please send more tomorrow.", "شکریہ۔ مزید کل بھیجیں۔", "Shukriya. Mazeed kal bhejein."),
    "Not found.": ("Not found.", "نہیں ملا۔", "Nahi mila."),
    "database unavailable": ("The database is not available right now.", "ڈیٹا بیس ابھی دستیاب نہیں۔", "Database abhi available nahi."),
    "This plan is coming soon. Continue with the Free plan for now.": ("This plan is coming soon. Continue with the Free plan for now.", "یہ پلان جلد آ رہا ہے۔ فی الحال فری پلان جاری رکھیں۔", "Yeh plan jald aa raha hai. Filhal Free plan jari rakhein."),
}

# ---- messages with variables: (regex, en template, ur template, roman template or None)
# Groups are g1, g2 ... and are put back into the template with str.format.
PATTERNS: list[tuple] = [
    (r"Customer ID (?P<g1>.+) nahi mila\.", "Customer ID {g1} not found.", "کسٹمر آئی ڈی {g1} نہیں ملی۔", None),
    (r"Kai customers match karte hain: (?P<g1>.+)\. Poora naam batayein\.", "Several customers match: {g1}. Enter the full name.", "کئی کسٹمر ملتے ہیں: {g1}۔ پورا نام بتائیں۔", None),
    (r"(?P<g1>.+) abhi register nahi hai\. Pehle customer profile banayein\.", "{g1} is not registered yet. Create the customer profile first.", "{g1} ابھی رجسٹر نہیں ہے۔ پہلے کسٹمر پروفائل بنائیں۔", None),
    (r"'(?P<g1>.+)' ki qeemat inventory mein nahi hai\. Qeemat bata dein\.", "The price of '{g1}' is not in the inventory. Please tell the price.", "'{g1}' کی قیمت انوینٹری میں نہیں ہے۔ قیمت بتا دیں۔", None),
    (r"(?P<g1>.+) ka stock kam hai \(maujood: (?P<g2>.+)\)\.", "Not enough stock of {g1} (available: {g2}).", "{g1} کا اسٹاک کم ہے (موجود: {g2})۔", None),
    (r"(?P<g1>.+) ka stock kam hai, kisi aur sale ne abhi use kar liya\.", "Not enough stock of {g1}; another sale has just used it.", "{g1} کا اسٹاک کم ہے، کسی اور سیل نے ابھی استعمال کر لیا۔", None),
    (r"Credit limit Rs\. (?P<g1>.+) paar ho rahi hai \(baqi (?P<g2>.+) \+ naya (?P<g3>.+)\)\. Confirm karna ho to allow_over_limit chunein\.",
     "This goes over the credit limit of Rs. {g1} (balance {g2} + new {g3}). To confirm anyway, choose allow over limit.",
     "یہ ادھار کی حد Rs. {g1} سے بڑھ رہا ہے (باقی {g2} + نیا {g3})۔ پھر بھی تصدیق کرنی ہو تو حد سے زیادہ کی اجازت منتخب کریں۔", None),
    (r"Yeh number (?P<g1>.+) ke naam par pehle se register hai\.", "This number is already registered under {g1}.", "یہ نمبر {g1} کے نام پر پہلے سے رجسٹر ہے۔", None),
    (r"(?P<g1>.+) pehle se register hai\.", "{g1} is already registered.", "{g1} پہلے سے رجسٹر ہے۔", None),
    (r"(?P<g1>.+) register nahi hai\.", "{g1} is not registered.", "{g1} رجسٹر نہیں ہے۔", None),
    (r"(?P<g1>.+) ka baqi sirf Rs\. (?P<g2>.+) hai\.", "{g1} owes only Rs. {g2}.", "{g1} کا باقی صرف Rs. {g2} ہے۔", None),
    (r"Unknown tool: (?P<g1>.+)", "Unknown action: {g1}", "نامعلوم عمل: {g1}", "Na-maloom amal: {g1}"),
    (r"Arguments theek nahi: (?P<g1>.+)", "The details are not valid: {g1}", "تفصیلات درست نہیں: {g1}", None),
    (r"Entry mukammal nahi: (?P<g1>.+)", "The entry is incomplete: {g1}", "انٹری مکمل نہیں: {g1}", None),
    (r"AI service abhi available nahi: (?P<g1>.+)", "The AI service is not available right now: {g1}", "اے آئی سروس ابھی دستیاب نہیں: {g1}", None),
    (r"Wajah in mein se ho: (?P<g1>.+)", "The reason must be one of: {g1}", "وجہ ان میں سے ہو: {g1}", None),
    (r"Stock manfi nahi ho sakta \(maujood: (?P<g1>.+)\)\.", "Stock cannot go below zero (available: {g1}).", "اسٹاک منفی نہیں ہو سکتا (موجود: {g1})۔", None),
    (r"Too many wrong attempts\. Try again in (?P<g1>.+) minutes\.", "Too many wrong attempts. Try again in {g1} minutes.", "بہت زیادہ غلط کوششیں۔ {g1} منٹ بعد دوبارہ کوشش کریں۔", "Bohat zyada ghalat koshishein. {g1} minute baad dobara koshish karein."),
]

# Language of the request being served ("en", "ur", "roman") or None when the client did not say. Set by install().
LANG: ContextVar[Optional[str]] = ContextVar("dukandar_lang", default=None)

# Other modules register their own messages here (same shape as CATALOGUE).
EXTRA: dict[str, tuple] = {
    "Koi cheez pehchani nahi gayi. Haath se chunein ya dobara bolein.": ("No item was recognised. Pick the items by hand or speak again.", "کوئی چیز پہچانی نہیں گئی۔ ہاتھ سے چنیں یا دوبارہ بولیں۔", None),
    # cash box, re-order
    "Qism 'owner_draw', 'owner_add' ya 'purchase' ho sakti hai.": ("The type can be owner_draw, owner_add or purchase.", "قسم owner_draw، owner_add یا purchase ہو سکتی ہے۔", None),
    "Tadad zero se zyada honi chahiye.": ("The quantity must be more than zero.", "تعداد صفر سے زیادہ ہونی چاہیے۔", None),
    "Adaigi 'cash', 'credit' ya 'part' ho sakti hai.": ("Payment can be cash, credit or part.", "ادائیگی نقد، ادھار یا جزوی ہو سکتی ہے۔", None),
    "Khareed ki qeemat batayein.": ("Enter the buying price.", "خرید کی قیمت لکھیں۔", None),
    "Supplier ka naam batayein.": ("Enter the supplier's name.", "سپلائر کا نام لکھیں۔", None),
    "Abhi di gayi raqam poore bill se kam aur zero se zyada ho.": ("The amount paid now must be more than zero and less than the whole bill.", "ابھی دی گئی رقم صفر سے زیادہ اور پورے بل سے کم ہو۔", None),
    # account status and super admin
    "Yeh account intezar mein nahi hai.": ("This sign-up is not waiting for approval.", "یہ سائن اپ منظوری کے انتظار میں نہیں ہے۔", None),
    "Status active, suspended ya blocked ho sakta hai.": ("The status can be active, suspended or blocked.", "اسٹیٹس فعال، معطل یا بلاک ہو سکتا ہے۔", None),
    "Pehle is sign-up ko approve ya reject karein.": ("Approve or reject this sign-up first.", "پہلے اس سائن اپ کو منظور یا مسترد کریں۔", None),
    "Is account ko hatane ka amal chal raha hai.": ("This account is already being deleted.", "اس اکاؤنٹ کو ہٹانے کا عمل جاری ہے۔", None),
    "Is account ko hatane ka amal shuru nahi hua.": ("Deleting this account has not been started.", "اس اکاؤنٹ کو ہٹانے کا عمل شروع نہیں ہوا۔", None),
    "Dukaan malik ne abhi data download nahi kiya. Intezar karein.": ("The shop owner has not downloaded the data yet. Please wait.", "دکان کے مالک نے ابھی ڈیٹا ڈاؤن لوڈ نہیں کیا۔ انتظار کریں۔", None),
    "Naam kam az kam 2 harf ka ho.": ("The name must have at least 2 letters.", "نام کم از کم 2 حروف کا ہو۔", None),
    "Sahi mobile number likhein.": ("Enter a valid mobile number.", "درست موبائل نمبر لکھیں۔", None),
    "Sahi e-mail likhein.": ("Enter a valid e-mail address.", "درست ای میل لکھیں۔", None),
    "Yeh e-mail pehle se kisi aur account par hai.": ("This e-mail is already used by another account.", "یہ ای میل پہلے سے کسی اور اکاؤنٹ پر ہے۔", None),
    "Password kam az kam 6 harf ka ho.": ("The password must have at least 6 characters.", "پاس ورڈ کم از کم 6 حروف کا ہو۔", None),
    # supplier ledger
    "Saman ki miqdar aur rate sahi likhein.": ("Enter a valid quantity and rate for the goods.", "سامان کی مقدار اور ریٹ درست لکھیں۔", None),
    "Har line mein saman ka naam likhein.": ("Write the item name on every line.", "ہر لائن میں سامان کا نام لکھیں۔", None),
    "Payment ka tareeqa theek nahi.": ("The payment method is not valid.", "ادائیگی کا طریقہ درست نہیں۔", None),
    "Abhi di gayi raqam bill se zyada nahi ho sakti.": ("The amount paid now cannot be more than the bill.", "ابھی دی گئی رقم بل سے زیادہ نہیں ہو سکتی۔", None),
    "Yeh entry nahi mili.": ("This entry was not found.", "یہ اندراج نہیں ملا۔", None),
    "Yeh supplier nahi mila.": ("This supplier was not found.", "یہ سپلائر نہیں ملا۔", None),
    # galla and expenses
    "Raqam manfi nahi ho sakti.": ("The amount cannot be negative.", "رقم منفی نہیں ہو سکتی۔", None),
    "Yeh kharcha nahi mila.": ("This expense was not found.", "یہ خرچہ نہیں ملا۔", None),
    "Kharche ki qism likhein.": ("Write the expense category.", "خرچے کی قسم لکھیں۔", None),
    # status messages shown at sign-in
    "Your account is waiting for approval from the Smart Dukandar team.": ("Your account is waiting for approval from the Smart Dukandar team.", "آپ کا اکاؤنٹ اسمارٹ دکاندار ٹیم کی منظوری کے انتظار میں ہے۔", "Aap ka account Smart Dukandar team ki manzoori ka intezar kar raha hai."),
    "Your account is temporarily suspended. Please contact support.": ("Your account is temporarily suspended. Please contact support.", "آپ کا اکاؤنٹ عارضی طور پر معطل ہے۔ براہ کرم سپورٹ سے رابطہ کریں۔", "Aap ka account waqti taur par mu'attal hai. Meharbani karke support se rabta karein."),
    "Your account has been blocked.": ("Your account has been blocked.", "آپ کا اکاؤنٹ بلاک کر دیا گیا ہے۔", "Aap ka account block kar diya gaya hai."),
    "Unknown status.": ("Unknown status.", "نامعلوم اسٹیٹس۔", "Namaloom status."),
    "This account cannot be created.": ("This account cannot be created.", "یہ اکاؤنٹ نہیں بن سکتا۔", "Yeh account nahi ban sakta."),
    "This account is being deleted. Download your data.": ("This account is being deleted. Download your data.", "یہ اکاؤنٹ ہٹایا جا رہا ہے۔ اپنا ڈیٹا ڈاؤن لوڈ کریں۔", "Yeh account hataya ja raha hai. Apna data download karein."),
}

_COMPILED = [(re.compile(p, re.S), en, ur, ro) for p, en, ur, ro in PATTERNS]


def lang_from_header(value: Optional[str]) -> str:
    v = (value or "").strip().lower()
    return v if v in LANGS else "en"


def _entry(msg: str):
    return EXTRA.get(msg) or CATALOGUE.get(msg)


def has(msg: str) -> bool:
    """True when the message (or a message with the same shape) is in the catalogue."""
    if _entry(msg) is not None:
        return True
    return any(rx.fullmatch(msg) for rx, *_ in _COMPILED)


def translate(msg: str, lang: str) -> str:
    if not isinstance(msg, str) or lang not in LANGS:
        return msg
    hit = _entry(msg)
    if hit is not None:
        en, ur, ro = hit
        return {"en": en if en is not None else msg, "ur": ur, "roman": ro if ro is not None else msg}[lang]
    for rx, en, ur, ro in _COMPILED:
        m = rx.fullmatch(msg)
        if m:
            tpl = {"en": en, "ur": ur, "roman": ro if ro is not None else None}[lang]
            return msg if tpl is None else tpl.format(**m.groupdict())
    return msg


def translate_detail(detail: Any, lang: str) -> Any:
    """HTTPException detail can be text or {"field", "message"}; translate the text parts only."""
    if isinstance(detail, str):
        return translate(detail, lang)
    if isinstance(detail, dict) and isinstance(detail.get("message"), str):
        return {**detail, "message": translate(detail["message"], lang)}
    return detail


# Pydantic's own wording for bad input, by error type: (ur, roman). English is left as Pydantic writes it.
VALIDATION = {
    "string_too_short": ("کم از کم {min_length} حروف ہونے چاہییں", "Kam az kam {min_length} huroof hone chahiyein"),
    "string_too_long": ("زیادہ سے زیادہ {max_length} حروف ہو سکتے ہیں", "Zyada se zyada {max_length} huroof ho sakte hain"),
    "missing": ("یہ خانہ ضروری ہے", "Yeh khana zaroori hai"),
    "int_parsing": ("پورا عدد لکھیں", "Poora adad likhein"),
    "int_type": ("پورا عدد لکھیں", "Poora adad likhein"),
    "float_parsing": ("درست عدد لکھیں", "Sahi adad likhein"),
    "greater_than": ("قدر {gt} سے زیادہ ہونی چاہیے", "Qadar {gt} se zyada honi chahiye"),
    "greater_than_equal": ("قدر کم از کم {ge} ہونی چاہیے", "Qadar kam az kam {ge} honi chahiye"),
    "less_than": ("قدر {lt} سے کم ہونی چاہیے", "Qadar {lt} se kam honi chahiye"),
    "less_than_equal": ("قدر زیادہ سے زیادہ {le} ہو سکتی ہے", "Qadar zyada se zyada {le} ho sakti hai"),
}
_VALIDATION_DEFAULT = ("درج کی گئی قدر درست نہیں", "Likhi hui qadar sahi nahi")


def validation_message(err: dict, lang: str) -> str:
    """The Pydantic error text in the screen language (English stays as Pydantic wrote it)."""
    if lang not in ("ur", "roman"):
        return err.get("msg", "")
    ur, ro = VALIDATION.get(err.get("type", ""), _VALIDATION_DEFAULT)
    try:
        return (ur if lang == "ur" else ro).format(**(err.get("ctx") or {}))
    except (KeyError, IndexError):
        return (ur if lang == "ur" else ro).split("{")[0].strip() or (_VALIDATION_DEFAULT[0] if lang == "ur" else _VALIDATION_DEFAULT[1])


def install(app) -> None:
    """Make every HTTP error answer in the language sent in the X-Lang header."""
    from fastapi.responses import JSONResponse
    from starlette.exceptions import HTTPException as StarletteHTTPException

    @app.middleware("http")
    async def _remember_lang(request, call_next):
        raw = request.headers.get("x-lang")
        token = LANG.set(lang_from_header(raw) if raw is not None else None)
        try:
            return await call_next(request)
        finally:
            LANG.reset(token)

    from fastapi.encoders import jsonable_encoder
    from fastapi.exceptions import RequestValidationError

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request, exc):
        lang = lang_from_header(request.headers.get("x-lang"))
        errors = [{**e, "msg": validation_message(e, lang)} for e in exc.errors()]
        return JSONResponse({"detail": jsonable_encoder(errors)}, status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request, exc):
        raw = request.headers.get("x-lang")   # no header (scripts, tests, old apps) = the message as written
        detail = exc.detail if raw is None else translate_detail(exc.detail, lang_from_header(raw))
        return JSONResponse({"detail": detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))
