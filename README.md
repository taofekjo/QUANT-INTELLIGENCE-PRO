# QUANT INTELLIGENCE PRO

مشروع مستقل لتحليل أسواق العملات الرقمية ورصد فرص ما قبل الاختراق، مع واجهة React وخلفية FastAPI.

## المبدأ التشغيلي
- Paper Trading فقط؛ لا توجد أوامر تداول حقيقية أو مفاتيح تداول.
- لا يُعلن عن أي محرك على أنه ACTIVE إلا بعد نجاح فحص مصدر البيانات واختبار الوظيفة.
- إشارات ما قبل الاختراق احتمالية وليست ضماناً؛ لا تدخل الصفقة لمجرد ارتفاع الدرجة.
- جميع اتصالات البورصات في هذه النسخة للقراءة العامة فقط.

## مصادر بيانات السوق
- **Binance Spot وBinance USD-M Futures**: مصدر أساسي للتيكرات، شموع OHLCV، دفتر الأوامر، العقود المفتوحة، ومعدلات التمويل.
- **Bybit Spot وBybit Linear**: مصدر أساسي موازٍ مع دعم بيانات الشموع والدفتر والعقود والفائدة المفتوحة والتمويل.
- **OKX**: مصدر إضافي احتياطي/مقارن في نقاط التكامل الحالية.
- لا تُستخدم مفاتيح تداول. لا يحتوي موصل Binance على واجهات إرسال أوامر.
- عند تعطل أحد المصدرين الأساسيين، يستمر المسح من المصدر المتاح، ويسجل المصدر المتعطل في `provider_errors`. لا تُخفى أخطاء الحظر الجغرافي أو حدود المعدل.

## البنية
- `backend/`: FastAPI، موصلات Binance وBybit وOKX، ماسح فرص Spot وFutures، أدوات التحليل، سجل حالة المحركات، محاكاة الصفقات، وإشعارات Telegram.
- `frontend/`: واجهة React/Vite.
- `docs/`: سياسات تفعيل المحركات وحدود التحليل والتدقيق.

## تشغيل محلي
### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:app --reload
```
افتح `http://127.0.0.1:8000/docs`.

### Frontend
```bash
cd frontend
npm install
npm run dev
```

## واجهات أساسية
- `/api/health`
- `/api/engines`
- `/api/engines/runtime`
- `/api/opportunities`
- `/api/futures/opportunities`
- `/api/derivatives/{symbol}`
- `/api/pro-tools`

## حدود يجب عدم تجاوزها
- توفر بيانات السوق لا يعني أن كل أداة اجتازت اختبارها الوظيفي؛ راجع حالة كل محرك وسبب الفشل.
- تدفق التصفية الحالي يعتمد WebSocket العام لـ Bybit؛ لم يُدمج بعد تدفق تصفية Binance.
- الأخبار وMT5 لا يُعلنان نشطين قبل دمج مزود/جسر قابل للاختبار.
- استمرارية سجل Paper Trading وإعدادات Telegram تتطلب تخزيناً دائماً في بيئة النشر.
- لا يوجد إثبات أداء تنبؤي قبل إنشاء اختبار تاريخي يمنع تسرب البيانات المستقبلية.
- لا يوجد تنفيذ صفقات حقيقية، ويجب أن تبقى `trading_mode=paper` و`live_trading_enabled=false`.

## سياسة تفعيل المحركات
المحرك ACTIVE فقط بعد نجاح اتصال مصدره، وصحة وحداثة البيانات، والاختبار الوظيفي. عند فشل مصدر واحد مع نجاح مصدر بديل، يجب إظهار المصدر المستخدم والأخطاء الجزئية بوضوح. راجع `docs/ENGINE_ACTIVATION_POLICY.md`.


## Wajeh-inspired tool integrations (preview)
The preview UI exposes shortcuts that reuse existing, testable QUANT INTELLIGENCE PRO calculations:

| Reference tool | Current implementation used | Boundary |
|---|---|---|
| Candle Hunter | Japanese candle patterns | Basic closed-candle patterns; not a guaranteed pre-close prediction |
| Rising Bottoms Radar | Rising-channel regression | Approximation; does not prove a sequence of rising swing lows |
| Smart Zones Radar | Support/resistance snapshot | Price levels only; no claim of institutional order-block detection |
| Market Filter Radar | Existing professional market filter | Uses the current market scanner |
| Trading Support Radar | Support/resistance snapshot | Technical levels calculated from OHLCV |
| Order Pulse | Public order-book imbalance | Visible public depth only; hidden orders are not observable |
| Sonar | Volume/activity scanner | Unusual activity filter, not a guaranteed explosion predictor |
| Smart Chart Wall | Multi-timeframe chart analysis | Uses the available 5m/15m/1h/4h candle feeds |

The private RK/RK1/RK2 algorithms and the exact Spot Lag Radar methodology were not observable from the supplied public pages, so no implementation is claimed for them. The cross-exchange basis calculation is available inside the 156-configuration analysis API.

The current 156 catalogue is 12 calculation families x 13 lookback windows, not 156 independent algorithms. The Engine Center labels this accurately. Paper Trading remains enforced; live trading is disabled.

## تكامل أدوات التحليل المزدوج
- أدوات واجهة التحليل المستوحاة من الوظائف العامة في Wajeh تستخدم endpoint: `/api/pro-tools/{tool_id}/compare`.
- ينفذ الخادم الأداة مرتين بصورة مستقلة: مرة ببيانات Binance ومرة ببيانات Bybit.
- تظهر نتيجة كل مزود منفصلة، ولا تكون الحالة الإجمالية `ACTIVE` إلا إذا أعاد المصدران بيانات قابلة للاستخدام؛ فشل أحدهما يجعل النتيجة `DEGRADED`.
- هذا التكامل لا يدعي نسخ خوارزميات Wajeh الداخلية؛ هو تنفيذ محلي للوظائف العامة التي أمكن استنتاجها من أسماء الأدوات وصفحاتها المتاحة.
- لا تزال بعض الأدوات تقريبية أو محدودة بالنطاق الموثق، ويجب عدم اعتبارها تنبؤاً مضموناً أو كشفاً للأوامر المخفية.
