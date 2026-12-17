"""dtlayout.phrases – short phrases with ONE right translation (rule 3.5) and codes that are never touched (rule 3.7).

A translation model needs a sentence.  Alone, 'Coming Soon!' became «به زودی میرم!», 'Visa Type' «مشاهدهٔ نوع»,
'policy' of an insurance «سیاست».  Titles, buttons and form labels are therefore looked up here first; everything
that is not in the table goes to the model as before."""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

_FA = """
coming soon = به‌زودی | get social = شبکه‌های اجتماعی ما | follow us = ما را دنبال کنید
follow us on = ما را دنبال کنید در | find us on = ما را پیدا کنید در | connect with us = با ما در ارتباط باشید
contact us = تماس با ما | contact = تماس | about us = دربارهٔ ما | our services = خدمات ما | our team = تیم ما
our mission = مأموریت ما | our vision = چشم‌انداز ما | mission statement = بیانیهٔ مأموریت | mission = مأموریت
vision = چشم‌انداز | our story = داستان ما | corporate status = وضعیت حقوقی شرکت | learn more = بیشتر بدانید
read more = ادامهٔ مطلب | more information = اطلاعات بیشتر | order now = همین حالا سفارش دهید | buy now = همین حالا بخرید
shop now = خرید کنید | book now = همین حالا رزرو کنید | sign up = ثبت‌نام | sign in = ورود | log in = ورود
subscribe = اشتراک | download = دانلود | new = جدید | new and revised = جدید و بازنگری‌شده | revised = بازنگری‌شده
new products = محصولات جدید | products = محصولات | product = محصول | features = ویژگی‌ها | benefits = مزایا
specifications = مشخصات | price = قیمت | prices = قیمت‌ها | price list = فهرست قیمت | free = رایگان | sale = حراج
special offer = پیشنهاد ویژه | special offers = پیشنهادهای ویژه | welcome = خوش آمدید | opening hours = ساعات کار
location = نشانی | locations = نشانی‌ها | directions = مسیر دسترسی | gallery = نگارخانه | news = اخبار | events = رویدادها
frequently asked questions = پرسش‌های متداول | faq = پرسش‌های متداول | table of contents = فهرست مطالب | contents = فهرست مطالب
customer service = خدمات مشتریان | ordering information = اطلاعات سفارش | how to order = روش سفارش | order form = فرم سفارش
terms and conditions = شرایط و ضوابط | terms of use = شرایط استفاده | privacy policy = سیاست حفظ حریم خصوصی
all rights reserved = همهٔ حقوق محفوظ است | and = و | or = یا | and or = و/یا | note = نکته | notes = نکته‌ها | warning = هشدار
caution = احتیاط | important = مهم | attention = توجه | tip = نکته | tips = نکته‌ها | example = مثال
name = نام | full name = نام و نام خانوادگی | first name = نام | given name = نام | given names = نام | middle name = نام میانی
last name = نام خانوادگی | surname = نام خانوادگی | family name = نام خانوادگی | maiden name = نام خانوادگی پیش از ازدواج
father s name = نام پدر | mother s name = نام مادر | father name = نام پدر | name of applicant = نام متقاضی
applicant = متقاضی | applicant name = نام متقاضی | nickname = نام مستعار | title = عنوان | date = تاریخ | time = زمان
date of birth = تاریخ تولد | birth date = تاریخ تولد | birthdate = تاریخ تولد | birthday = تاریخ تولد | place of birth = محل تولد
date and place of birth = تاریخ و محل تولد | age = سن | gender = جنسیت | sex = جنسیت | male = مرد | female = زن
nationality = ملیت | citizenship = تابعیت | religion = دین | civil status = وضعیت تأهل | marital status = وضعیت تأهل
single = مجرد | married = متأهل | divorced = مطلقه | widowed = همسر فوت‌شده | widow = همسر فوت‌شده | separated = جداشده
address = نشانی | home address = نشانی منزل | permanent address = نشانی دائمی | present address = نشانی فعلی
current address = نشانی فعلی | mailing address = نشانی پستی | business address = نشانی محل کار | street = خیابان
city = شهر | state = استان | province = استان | country = کشور | zip code = کد پستی | postal code = کد پستی | postcode = کد پستی
phone = تلفن | telephone = تلفن | tel = تلفن | telephone number = شمارهٔ تلفن | phone number = شمارهٔ تلفن | tel no = شمارهٔ تلفن
contact number = شمارهٔ تماس | contact no = شمارهٔ تماس | mobile = تلفن همراه | mobile number = شمارهٔ تلفن همراه
mobile no = شمارهٔ تلفن همراه | cell phone = تلفن همراه | cellphone no = شمارهٔ تلفن همراه | fax = نمابر | email = ایمیل
e mail = ایمیل | email address = نشانی ایمیل | e mail address = نشانی ایمیل | website = وب‌سایت
signature = امضا | signed = امضاشده | signature of applicant = امضای متقاضی | applicant s signature = امضای متقاضی
signature over printed name = نام و امضا | date signed = تاریخ امضا | stamp = مهر | seal = مهر | signature and stamp = مهر و امضا
stamp and signature = مهر و امضا | date of issue = تاریخ صدور | issue date = تاریخ صدور | issued on = تاریخ صدور
date of expiry = تاریخ انقضا | expiry date = تاریخ انقضا | expiration date = تاریخ انقضا | valid until = معتبر تا
valid from = معتبر از | place of issue = محل صدور | issued by = صادرکننده | issuing authority = مرجع صدور | authority = مرجع صدور
passport = گذرنامه | passport no = شمارهٔ گذرنامه | passport number = شمارهٔ گذرنامه | visa type = نوع ویزا | type of visa = نوع ویزا
id no = شمارهٔ شناسایی | id number = شمارهٔ شناسایی | identity card = کارت شناسایی | national id = شناسهٔ ملی
personal no = شمارهٔ شخصی | document no = شمارهٔ سند | registration no = شمارهٔ ثبت | registration number = شمارهٔ ثبت
registration form = فرم ثبت‌نام | application form = فرم درخواست | application date = تاریخ درخواست | form = فرم
personal information = اطلاعات شخصی | personal details = مشخصات فردی | personal data = اطلاعات شخصی
contact information = اطلاعات تماس | contact details = اطلاعات تماس | emergency contact = تماس اضطراری
in case of emergency = در مواقع اضطراری | relationship = نسبت | occupation = شغل | profession = حرفه | employer = کارفرما
name of employer = نام کارفرما | company = شرکت | company name = نام شرکت | position = سمت | department = بخش | salary = حقوق
education = تحصیلات | educational background = سوابق تحصیلی | school = مدرسه | university = دانشگاه | degree = مدرک تحصیلی
work experience = سابقهٔ کار | experience = سابقه | skills = مهارت‌ها | languages = زبان‌ها | height = قد | weight = وزن
blood type = گروه خونی | yes = بله | no = خیر | none = هیچ‌کدام | other = سایر | others = سایر | n a = ندارد | total = جمع کل
subtotal = جمع جزء | amount = مبلغ | quantity = تعداد | qty = تعداد | description = شرح | unit price = قیمت واحد | item = قلم
remarks = ملاحظات | comments = توضیحات | approved by = تأییدکننده | prepared by = تهیه‌کننده | checked by = بررسی‌کننده
received by = دریافت‌کننده | for office use only = فقط برای استفادهٔ اداری | office use only = فقط برای استفادهٔ اداری
please print = لطفاً خوانا بنویسید | please specify = لطفاً مشخص کنید | page = صفحه | number = شماره | no of days = تعداد روزها
insurance = بیمه | insurance policy = بیمه‌نامه | policy = بیمه‌نامه | policy no = شمارهٔ بیمه‌نامه | policy number = شمارهٔ بیمه‌نامه
policy holder = بیمه‌گذار | policyholder = بیمه‌گذار | insured = بیمه‌شده | insured person = بیمه‌شده | insurer = بیمه‌گر
the insurer = بیمه‌گر | premium = حق بیمه | coverage = پوشش | coverages = پوشش‌ها | benefit = مزایا | deductible = فرانشیز
limit = سقف | duration = مدت | duration of stay = مدت اقامت | period of insurance = مدت بیمه | start date = تاریخ شروع
end date = تاریخ پایان | from = از | to = تا | destination = مقصد | travel insurance = بیمهٔ مسافرتی | plan = طرح | loan type = نوع وام
loan amount = مبلغ وام | borrower = وام‌گیرنده | co borrower = وام‌گیرندهٔ مشترک | bank = بانک | account number = شمارهٔ حساب
account no = شمارهٔ حساب | account name = نام صاحب حساب | branch = شعبه | certificate = گواهی | diploma = دیپلم | transcript = ریزنمرات
grade = نمره | grades = نمره‌ها | credits = واحدها | semester = نیم‌سال | course = درس | student = دانشجو | student name = نام دانشجو
parent guardian = ولی یا سرپرست | guardian = سرپرست | witness = شاهد | introduction = مقدمه | index = نمایه
photo = عکس | photograph = عکس | attach photo here = عکس را اینجا بچسبانید | type = نوع | category = دسته | status = وضعیت
language = زبان | year = سال | month = ماه | day = روز | monday = دوشنبه | tuesday = سه‌شنبه | wednesday = چهارشنبه
president s message = پیام رئیس | message from the president = پیام رئیس | director s message = پیام مدیر | moving forward = رو به جلو
tel number = شمارهٔ تلفن | mobile phone number = شمارهٔ تلفن همراه | nick name = نام مستعار | mr ms = آقا/خانم
hobbies sports = سرگرمی‌ها/ورزش‌ها | special skills = مهارت‌های ویژه | residence = محل سکونت | initiation = عضوگیری
registration = ثبت‌نام | city municipality = شهر/شهرداری | provincial or state = استان یا ایالت | university college = دانشگاه/کالج
junior = نوجوانان | community = جامعه | chapter = شعبه | batch = دوره | month year = ماه/سال | place = محل | sponsor = حامی
subdivision brgy name = نام شهرک یا محله | chapter council = شعبه/شورا | city municipal council chairman = رئیس شورای شهر
other organizations club association = سازمان‌ها، باشگاه‌ها و انجمن‌های دیگر | chapter officer gt = مسئول شعبه (GT)
chapter affiliation welcoming chapter = شعبهٔ عضویت/شعبهٔ پذیرنده
grade level = پایهٔ تحصیلی | regular = عادی | transferee = انتقالی | repeater = تکرار پایه | mother tongue = زبان مادری
ethnicity = قومیت | dialect = گویش | school id no = شمارهٔ شناسایی مدرسه | name of school = نام مدرسه | school name = نام مدرسه
name of adviser = نام استاد راهنما | class adviser = معلم راهنما | guardian name = نام سرپرست | guardian s name = نام سرپرست
mother maiden name = نام خانوادگی پیش از ازدواج مادر | mother s maiden name = نام خانوادگی پیش از ازدواج مادر
documents submitted = مدارک ارائه‌شده | birth certificate = گواهی تولد | good moral cert = گواهی حسن رفتار
good moral certificate = گواهی حسن رفتار | clearance = تسویه‌حساب | other notes = یادداشت‌های دیگر | other details = جزئیات دیگر
data processing = پردازش داده‌ها | date of registration = تاریخ ثبت‌نام | date of entrance = تاریخ ورود | basic profile = مشخصات پایه
enrolment profile = مشخصات ثبت‌نام | enrollment profile = مشخصات ثبت‌نام | previous enrolment = ثبت‌نام پیشین
previous enrollment = ثبت‌نام پیشین | registration in charge = مسئول ثبت‌نام | individual registration form = فرم ثبت‌نام فردی
afghanistan = افغانستان | albania = آلبانی | algeria = الجزایر | antarctica = جنوبگان | argentina = آرژانتین | armenia = ارمنستان
australia = استرالیا | austria = اتریش | azerbaijan = جمهوری آذربایجان | bahrain = بحرین | bangladesh = بنگلادش | belgium = بلژیک
borneo = بورنئو | brazil = برزیل | brunei = برونئی | bulgaria = بلغارستان | cambodia = کامبوج | canada = کانادا | chile = شیلی
china = چین | colombia = کلمبیا | croatia = کرواسی | cuba = کوبا | cyprus = قبرس | czech republic = جمهوری چک | denmark = دانمارک
ecuador = اکوادور | egypt = مصر | england = انگلستان | estonia = استونی | europe = اروپا | finland = فنلاند | france = فرانسه
galapagos = گالاپاگوس | georgia = گرجستان | germany = آلمان | greece = یونان | hong kong = هنگ‌کنگ | hungary = مجارستان
iceland = ایسلند | india = هند | indonesia = اندونزی | iran = ایران | iraq = عراق | ireland = ایرلند | italy = ایتالیا | japan = ژاپن
jordan = اردن | kazakhstan = قزاقستان | kenya = کنیا | kuwait = کویت | laos = لائوس | latin america = آمریکای لاتین | lebanon = لبنان
luxembourg = لوکزامبورگ | malaysia = مالزی | maldives = مالدیو | mexico = مکزیک | mongolia = مغولستان | morocco = مراکش
myanmar = میانمار | nepal = نپال | netherlands = هلند | the netherlands = هلند | new zealand = نیوزیلند | norway = نروژ | oman = عمان
pakistan = پاکستان | peru = پرو | philippines = فیلیپین | the philippines = فیلیپین | poland = لهستان | portugal = پرتغال | qatar = قطر
romania = رومانی | russia = روسیه | saudi arabia = عربستان سعودی | scotland = اسکاتلند | serbia = صربستان | singapore = سنگاپور
slovakia = اسلواکی | slovenia = اسلوونی | south africa = آفریقای جنوبی | south korea = کرهٔ جنوبی | southeast asia = آسیای جنوب شرقی
spain = اسپانیا | sri lanka = سری‌لانکا | sweden = سوئد | switzerland = سوئیس | syria = سوریه | taiwan = تایوان | thailand = تایلند
tunisia = تونس | turkey = ترکیه | ukraine = اوکراین | united arab emirates = امارات متحدهٔ عربی | united kingdom = بریتانیا
united states = ایالات متحدهٔ آمریکا | usa = ایالات متحدهٔ آمریکا | uzbekistan = ازبکستان | vietnam = ویتنام
years = سال | months = ماه | days = روز | second edition = ویراست دوم | first edition = ویراست نخست | trusted for over = مورد اعتماد بیش از
booking conditions = شرایط رزرو | warmest regards = با گرم‌ترین درودها | kind regards = با احترام | best regards = با احترام
sincerely = با احترام | yours sincerely = با احترام | more information = اطلاعات بیشتر
first = اول | second = دوم | third = سوم | amount = مبلغ | term = مدت | interest = سود | penalty = جریمه | others = سایر
service fee = کارمزد | net proceeds = خالص پرداختی | amount of loan = مبلغ وام | old loan balance = ماندهٔ وام قبلی
home phone = تلفن منزل | cell phone = تلفن همراه | office phone = تلفن محل کار | employee id no = شمارهٔ کارمندی
years in service = سال‌های خدمت | company employer = شرکت/کارفرما | personal data = اطلاعات شخصی | loan information = اطلاعات وام
loan application = درخواست وام | loan computation = محاسبهٔ وام | name of borrower = نام وام‌گیرنده | outstanding balance = ماندهٔ بدهی
past due balance = ماندهٔ سررسیدگذشته | original principal = اصل وام | period covered = دورهٔ تحت پوشش | authorized officer = مسئول مجاز
signature over printed name = نام و امضا | without payoff = بدون تسویه | with payoff = با تسویه | loan payoff = تسویهٔ وام
educational = تحصیلی | multi purpose = چندمنظوره | hospitalization = بستری | wedding = ازدواج | travel = سفر | housing = مسکن
credit committee = کمیتهٔ اعتبارات | share capital = سهام سرمایه | share code = کد سهم | verified by date = تأییدکننده و تاریخ
insured signature = امضای بیمه‌شده | net premium = حق بیمهٔ خالص | total premium = کل حق بیمه
insured details = مشخصات بیمه‌شده | insurance details = مشخصات بیمه‌نامه | policy serial = سریال بیمه‌نامه | policy no = شمارهٔ بیمه‌نامه
agency code = کد نمایندگی | duration of covers = مدت پوشش | durationof covers = مدت پوشش | plan type = نوع طرح | zone = منطقه | covers = پوشش‌ها
cover amount = مبلغ پوشش | actual expenses = هزینه‌های واقعی | email = ایمیل | discount = تخفیف | vat = مالیات بر ارزش افزوده
total = جمع کل | date of issue = تاریخ صدور | legal assistance = مساعدت حقوقی | delivery of medicines = ارسال دارو
repatriation of mortal remains = انتقال جسد به کشور | advance of fund = پیش‌پرداخت وجه
picture = عکس | unit no bldg name = شمارهٔ واحد و نام ساختمان | street no street name = شماره و نام خیابان
name of batchmates = نام هم‌دوره‌ای‌ها | profession business position company = حرفه/کسب‌وکار، سمت/شرکت
highest academic attainment year graduated = بالاترین مدرک تحصیلی و سال فارغ‌التحصیلی
thursday = پنج‌شنبه | friday = جمعه | saturday = شنبه | sunday = یکشنبه | january = ژانویه | february = فوریه | march = مارس
april = آوریل | may = مه | june = ژوئن | july = ژوئیه | august = اوت | september = سپتامبر | october = اکتبر
november = نوامبر | december = دسامبر
insured signature = امضای بیمه‌شده | insurer signature = امضای بیمه‌گر | agent s code = کد نماینده | agent code = کد نماینده | agent = نماینده
insured s name surname = نام و نام خانوادگی بیمه‌شده | insured s name = نام بیمه‌شده | insured name = نام بیمه‌شده
name of countries to be visited = نام کشورهای مقصد | countries to be visited = کشورهای مقصد | validity days = مدت اعتبار (روز) | validity = اعتبار
net premium = حق بیمهٔ خالص | total premium = کل حق بیمه | gross premium = حق بیمهٔ ناخالص | passport no = شمارهٔ گذرنامه
applicant signature = امضای متقاضی | applicant s signature = امضای متقاضی | signature of applicant = امضای متقاضی
policyholder signature = امضای بیمه‌گذار | signature of the insured = امضای بیمه‌شده | authorized signature = امضای مجاز
multiple entries = چندبار ورود | multiple entry = چندبار ورود | single entry = یک‌بار ورود
"""
_AR = """
coming soon = قريبًا | get social = تابعونا على مواقع التواصل | follow us = تابعونا | contact us = اتصل بنا | contact = اتصال
about us = من نحن | our services = خدماتنا | mission statement = بيان المهمة | our mission = مهمتنا | vision = الرؤية
learn more = اعرف المزيد | read more = اقرأ المزيد | more information = مزيد من المعلومات | new = جديد | products = المنتجات
features = الميزات | price = السعر | welcome = مرحبًا | table of contents = جدول المحتويات | contents = المحتويات | and = و | or = أو
name = الاسم | full name = الاسم الكامل | first name = الاسم الأول | given names = الأسماء | last name = اسم العائلة
surname = اللقب | family name = اسم العائلة | date = التاريخ | time = الوقت | date of birth = تاريخ الميلاد
place of birth = مكان الميلاد | age = العمر | gender = الجنس | sex = الجنس | male = ذكر | female = أنثى | nationality = الجنسية
marital status = الحالة الاجتماعية | civil status = الحالة المدنية | single = أعزب | married = متزوج | address = العنوان
city = المدينة | country = البلد | postal code = الرمز البريدي | zip code = الرمز البريدي | phone = الهاتف | telephone = الهاتف
mobile = الهاتف المحمول | fax = الفاكس | email = البريد الإلكتروني | email address = البريد الإلكتروني | website = الموقع الإلكتروني
signature = التوقيع | date of issue = تاريخ الإصدار | date of expiry = تاريخ الانتهاء | expiry date = تاريخ الانتهاء
valid until = صالح حتى | passport = جواز السفر | passport no = رقم جواز السفر | passport number = رقم جواز السفر
visa type = نوع التأشيرة | registration form = استمارة التسجيل | application form = استمارة الطلب | yes = نعم | no = لا
other = أخرى | total = المجموع | amount = المبلغ | quantity = الكمية | description = الوصف | remarks = ملاحظات | note = ملاحظة
insurance = التأمين | insurance policy = وثيقة التأمين | policy = وثيقة التأمين | policy no = رقم الوثيقة | policy number = رقم الوثيقة
policy holder = حامل الوثيقة | insured = المؤمن عليه | premium = القسط | occupation = المهنة | company = الشركة | page = صفحة
"""


def _table(t: str) -> dict:
    out = {}
    for part in t.replace("\n", " | ").split("|"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    return out


TABLES = {"fa": _table(_FA), "ar": _table(_AR)}
# words whose meaning depends on the kind of document: only used there
ONLY = {"first": ("form",), "second": ("form",), "third": ("form",), "term": ("form",), "interest": ("form",),
        "others": ("form",), "amount": ("form", "certificate"),
        "policy": ("form", "id_doc", "certificate"), "limit": ("form",), "benefit": ("form",), "plan": ("form",),
        "insured": ("form",), "no": ("form", "id_doc"), "may": (), "march": (), "from": ("form",), "to": ("form",),
        "title": ("form",), "state": ("form",), "limited": (), "seal": ("form", "certificate"), "item": ("form",),
        "position": ("form",), "index": ("article", "manual", "brochure"), "new": ("brochure",), "sale": ("brochure",)}


def key(text: str) -> str:
    return " ".join(re.findall(r"[a-z]+", text.lower()))


def lookup(text: str, lang: str, kind: str = "") -> Optional[str]:
    """The fixed translation of a whole short block ('Coming Soon!' -> «به‌زودی!», 'Name:' -> «نام:»), or None.  The
    closing sign (! ? : …) and dashes around the phrase are kept."""
    t = " ".join((text or "").split())
    tab = TABLES.get(lang)
    t = re.sub(r"\b(Tel|No|Nos|Bldg|St|Mr|Mrs|Ms|Dr|Ave|Apt|Dept|Brgy|Ref|Reg|Cert|Lic)\.(?=[\s/])", r"\1", t, flags=re.I)
    if not tab or not t or len(t) > 60 or re.search(r"\d", t):
        return None
    m = re.fullmatch(r"([^\w]*)(.*?)([^\w]*)", t, re.S)
    if not m or re.search(r"[:;,.!?()\[\]=<>|]", m.group(2).replace("e.mail", "").replace("No.", "No").replace("n/a", "")):
        return None
    k = key(m.group(2))
    v = tab.get(k)
    two = re.split(r"\s+&\s+", m.group(2))
    if v is None and len(two) == 2 and lang in ("fa", "ar") and all(key(x) in tab and key(x) not in ONLY for x in two):
        v = (" و " if lang == "fa" else " و").join(tab[key(x)] for x in two)       # 'JAPAN & SOUTH KOREA'
    if v is None or (k in ONLY and kind not in ONLY[k]):
        return None
    tail = m.group(3)
    if lang in ("fa", "ar"):
        tail = tail.replace("?", "؟").replace(",", "،").replace(";", "؛")
    if tail.strip() == ".":                                    # 'No.' – the dot of an abbreviation
        tail = ""
    return f"{m.group(1)}{v}{tail}"


_WORDS4 = set("""and or for the new old yes no men man boy girl male all any not but per via his her our you your who why how
name date age sex city town zip tel fax cell mr mrs ms dr day days week year time hour am pm to of at in on by from with next
back page note code type term loan item cost fee free paid due sale best good help menu home work job bank cash card amount
area unit size rate tax sum net part step top left end stop open shut void copy seal sign sent mail post road st ave room
floor use used only same this that such them they else more less many one two three four five six ten nil none other""".split())


def short_code(t: str) -> bool:
    """'BPI', 'SA', 'NSCD' alone in a form – a code, not a word: kept (the model made countries of them: 'NYR' = Norway)."""
    return bool(re.fullmatch(r"[A-Z]{2,4}", t or "")) and t.lower() not in _WORDS4


def parts(text: str) -> list:
    """'ANTARCTICA | ARGENTINA | BORNEO' – a line of entries between upright strokes.  As ONE sentence the model lost half
    of them and invented others: every entry is translated on its own.  [] = no such line."""
    t = " ".join((text or "").split())
    ps = [x.strip() for x in re.split(r"\s[|·•]\s", t)]
    if len(ps) < 3 and not (len(ps) == 2 and " | " in t) or any(len(x.split()) > 7 for x in ps) or not all(ps):
        return []
    return ps


# ---------------------------------------------------------------- codes: kept letter for letter, in their own order
CODE = re.compile(
    r"\b\d+[A-Za-z]?(?:\.\d+)*(?:\([A-Za-z0-9]{1,5}\))+"                                   # 501(c)(3), 300.8(c)(13)
    r"|(?:\b\d+\s+)?(?:\bCFR\b|\bU\.?S\.?C\.?|§+)\s*§*\s*\d+(?:\.\d+)*(?:\([A-Za-z0-9]{1,5}\))*"   # 34 CFR §300.8(c)(13)
    r"|(?<!\w)§+\s*\d+(?:\.\d+)*(?:\([A-Za-z0-9]{1,5}\))*"
    r"|\b[A-Z]{1,4}[-/]?\d[\w./-]*\w\b"                                                      # Q40, A4-200, ISO9001
    r"|(?<![\w.])(?:\+|00)\d[\d ().\-]{6,}\d"                                               # +98 (21) 88700204
    r"|\+?\(?\d{1,4}\)?(?:[ .-]\(?\d{2,4}\)?){2,5}\b")                                        # phone numbers


def code_spans(text: str) -> List[Tuple[int, int]]:
    out = []
    for m in CODE.finditer(text):
        s, e = m.span()
        while e > s and text[e - 1] in ".,;: -":
            e -= 1
        if e - s >= 2:
            out.append((s, e))
    return out


# small words in capitals for emphasis ('they MUST meet', 'NO age limit'): words, not acronyms
SHOUT = set("""NO NOT MUST ALL ONLY ANY OR AND IF BUT YOU YOUR WE OUR US IS ARE WAS WILL CAN MAY DO DOES SHALL SHOULD NEVER
ALWAYS EVERY EACH BOTH NONE NEW FREE YES THE THIS THAT THESE THOSE FOR WITH WITHOUT FROM BEFORE AFTER PLEASE READ STOP
ONE TWO THREE HOW WHAT WHEN WHERE WHO WHY NOW HERE THERE ON IN OF TO BY AT AS BE IT""".split())


def calm(text: str, mixed: bool = False) -> str:
    """Emphasis in capitals inside a normal sentence goes to the model in small letters; sentences that are
    completely in capitals are handled elsewhere."""
    if not mixed and not re.search(r"[a-z]{3}", text):     # (mixed: a piece of a sentence that has small letters)
        return text
    ws = re.findall(r"\b[A-Z]{2,}\b", text)
    if not any(w in SHOUT for w in ws):
        return text

    def sub(m):
        w = m.group()
        if w not in SHOUT or w in ("US", "IT", "AS"):
            return w
        a = text[:m.start()].rstrip()
        first = not a or a[-1] in ".!?:•"
        return w.capitalize() if first else w.lower()
    return re.sub(r"\b[A-Z]{2,}\b", sub, text)


NAME_LABEL = re.compile(r"\b(?:name|names|surname|holder|insured|applicant|beneficiary|father|mother|spouse|bearer|"
                        r"student|patient|employee|signed by|authority|place of birth)\b", re.I)


def pair(text: str, lang: str, kind: str = ""):
    """'Policy No: 1401/280' -> ('شمارهٔ بیمه‌نامه:', '1401/280', is a name) – a known label and its value: the label has
    ONE right translation and the value must never get lost; None for everything else."""
    m = re.fullmatch(r"\s*([A-Za-z][^:]{1,48}?)\s*[:：]\s*(\S.{0,90}?)\s*", text or "", re.S)
    if not m or re.search(r"https?$|[.!?]$", m.group(1)):
        return None
    lab = lookup(re.sub(r"[()]", " ", m.group(1)), lang, kind or "form")
    if not lab:
        return None
    v = " ".join(m.group(2).split())
    name = bool(NAME_LABEL.search(m.group(1))) and v.upper() == v and not re.search(r"\d", v) and len(re.findall("[A-Z]", v)) >= 2
    return lab.strip() + ":", v, name
