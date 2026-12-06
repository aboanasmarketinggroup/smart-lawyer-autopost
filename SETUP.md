# النشر التلقائي لمنشورات المحامي الذكي

## الفكرة
- `posts/schedule.json`: جدول المنشورات. لكل منشور المنصة، وميعاد النشر بتوقيت الرياض، والنص، والصور.
- `media/`: صور المنشورات.
- `publish.py`: بينشر أي منشور جه ميعاده، وبيسجّله في `posts/published.json` عشان ما يتنشرش مرتين.
- GitHub Actions بيشغّل السكريبت كل ساعة ببلاش.
- أي منشور مكتوب جنبه `"enabled": false` مش هيتنشر لحد ما يتفعّل.

Claude بيملى الجدول والصور بنفسه. إنت مطلوب منك تحط المفاتيح مرة واحدة بس.

## المفاتيح
مكانها في الريبو: **Settings ← Secrets and variables ← Actions ← New repository secret**.
متبعتهاش في الشات أبداً.

### إنستجرام (مجاني)
1. حوّل حساب إنستجرام لحساب **Business**، واربطه بصفحة فيسبوك.
2. من developers.facebook.com اعمل App من نوع Business، وضيف له منتج Instagram (Graph API).
3. من Graph API Explorer طلّع **Long-lived Access Token** بالصلاحيات دي:
   `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`.
4. هات **Instagram Business Account ID**.
5. ضيفهم كـSecrets بالأسماء دي: `IG_ACCESS_TOKEN` و`IG_USER_ID`.

التوكن طويل المدة بيقعد حوالي ٦٠ يوم، وبعدها بيتجدد.

### لينكدإن
1. من developer.linkedin.com اعمل App واربطه بصفحة الشركة.
2. فعّل منتج **Share on LinkedIn**، ولو هتنشر باسم الصفحة اطلب **Community Management API**.
3. طلّع Access Token بصلاحية `w_member_social`، أو `w_organization_social` لو هتنشر باسم الصفحة.
4. ضيف الـSecrets دي:
   - `LINKEDIN_ACCESS_TOKEN`
   - `LINKEDIN_AUTHOR_URN`: يكون `urn:li:organization:رقم_الصفحة` أو `urn:li:person:المعرف`

### X
1. من developer.x.com اعمل مشروع وApp، واديله صلاحية **Read and Write**.
2. طلّع المفاتيح التالية وضيفها كـSecrets بنفس الأسماء:
   `X_API_KEY`, `X_API_SECRET`, `X_ACCESS_TOKEN`, `X_ACCESS_SECRET`

لو النشر عن طريق الـAPI طلع بفلوس على حسابك، سيب منشورات X من غير تفعيل، وجدولها من جوه X.

### تيك توك
النشر الأوتوماتيك محتاج موافقة تيك توك على التطبيق، فيفضل يدوي أو من TikTok Studio. منشورات تيك توك موجودة في الجدول للتذكير بس.

## التجربة
من تبويب **Actions** اختار **Publish scheduled posts** ← **Run workflow**:
- `dry_run = 1` بيطبع اللي هيتنشر من غير ما ينشر حاجة فعلاً.
- `only_id = post03-linkedin` بينشر منشور واحد بس دلوقتي.

ملاحظة: الريبو لازم يكون **عام (Public)**، لأن إنستجرام بيسحب الصور من رابط عام.
