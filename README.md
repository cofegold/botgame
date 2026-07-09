# 🕵️ بازی «معمای تفکر جانبی با هوش مصنوعی» — بات تلگرام

هوش مصنوعی (Claude) یه معمای مرموز می‌سازه، کاربر با سؤال‌های بله/خیر راز رو کشف
می‌کنه، و در پایان هوش مصنوعی حدس نهایی رو داوری می‌کنه.

## فایل‌های پروژه
```
.
├── puzzle_ai_bot.py
├── requirements.txt
├── render.yaml
└── .gitignore
```

⚠️ **نکته‌ی مهم (بر اساس تجربه‌ی بار قبل):** همه‌ی این فایل‌ها رو مستقیم توی
**ریشه‌ی ریپازیتوری** گیت‌هاب قرار بده، نه داخل یه پوشه‌ی زیرمجموعه. اگه توی
پوشه گذاشتیشون، توی تنظیمات Render باید مقدار **Root Directory** رو با اسم اون
پوشه پر کنی.

---

## ۱) گرفتن کلیدها

**توکن بات (از BotFather):**
1. توی تلگرام به [@BotFather](https://t.me/BotFather) پیام بده.
2. `/newbot` → اسم و یوزرنیم انتخاب کن → توکن رو نگه دار.

**کلید Anthropic API (برای هوشمند بودن بازی):**
1. وارد [console.anthropic.com](https://console.anthropic.com) شو.
2. یه API key بساز (بخش API Keys) و نگه‌ش دار.
3. توجه کن این سرویس مصرف‌محور (pay-as-you-go) هست؛ برای این بازی مصرف توکن
   خیلی کمه (هر سؤال چند صدم سنت).

> اگه `ANTHROPIC_API_KEY` رو تنظیم نکنی، بات کار می‌کنه ولی فقط از دو معمای
> از پیش نوشته‌شده استفاده می‌کنه و نمی‌تونه به سؤال‌های آزاد جواب هوشمند بده.

---

## ۲) آپلود روی گیت‌هاب

```bash
git init
git add .
git commit -m "Initial commit: AI puzzle telegram bot"
git branch -M main
git remote add origin https://github.com/USERNAME/REPO-NAME.git
git push -u origin main
```

---

## ۳) دیپلوی روی Render

1. وارد [render.com](https://render.com) شو → **New +** → **Blueprint**
2. ریپازیتوری رو انتخاب کن؛ رندر فایل `render.yaml` رو خودش می‌خونه.
3. وقتی مقدار `BOT_TOKEN` و `ANTHROPIC_API_KEY` رو خواست، هر دو رو وارد کن.
4. **Apply** بزن و صبر کن دیپلوی تموم بشه.

اگه به‌جای Blueprint، سرویس رو دستی (**New + → Web Service**) ساختی، حتماً
مطمئن شو:
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `python puzzle_ai_bot.py`
- متغیرهای محیطی `BOT_TOKEN` و `ANTHROPIC_API_KEY` رو دستی توی بخش
  **Environment** اضافه کن.

---

## نکات مهم پلن رایگان رندر
- سرویس رایگان بعد از ~۱۵ دقیقه بی‌فعالیتی خاموش می‌شه؛ اولین پیام بعدی چند
  ثانیه طول می‌کشه تا بات بیدار بشه.
- پایگاه‌داده SQLite (`puzzle_data.db`) با هر ریدیپلوی ریست می‌شه. برای امتیاز
  دائمی، از Render Postgres یا یه دیسک دائمی (Persistent Disk، روی پلن پولی)
  استفاده کن.

---

## اجرای لوکال

```bash
pip install -r requirements.txt
export BOT_TOKEN="توکن-بات-تو"
export ANTHROPIC_API_KEY="کلید-تو"
python puzzle_ai_bot.py
```

توی تلگرام `/start` بزن و بازی رو شروع کن!
