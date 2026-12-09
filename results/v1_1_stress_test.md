| Case | Test | Latency (ms) | Sanitized Output |
|---|---|---|---|
| 1 | Ramesh baseline (Name, PAN, Phone) | 3304 | `Hi, I'm <PERSON_f99d2301>. My PAN is <PAN_7d953a72> and my phone is ******3210. Please summarise my loan statu...` |
| 2 | Formatting variants & Hindi digits | 19 | `PAN <PAN_8724a734>, mobile ***********3210, alt ******** 210, Hindi ??????????.` |
| 3 | Order ID (random 12 digits, no context) | 25 | `Your shipment <PERSON_bf5ac6af> is scheduled for delivery tomorrow.` |
| 4 | Valid checksum 12-digit ID (with context) | 24 | `Customer national ID [SYNTHETIC_VERHOEFF_ID] verified at branch.` |
| 5 | Titled & title-less names | 10 | `Mr. <PERSON_923da364> approved it; <PERSON_510bb368> ne bola ki Priya met <PERSON_80254833> at the office.` |
| 6 | Harmless capitalized text (over-masking) | 13 | `Invoice Summary from Chennai Silks, Tata Motors Ltd, Product Launch Report.` |
| 7 | Tricky evasions (newline, words, JSON) | 16 | `Phone 98765- 43210, amount nine eight seven, JSON: {"user": "<PERSON_9691cc41>"}` |
| 8 | Mixed (Email, UPI, IFSC) | 9 | `Reach <EMAIL_678477e1> or UPI <UPI_ID_f3c20735>, IFSC HDFC0001234.` |
| 9 | Long multi-page document (~2,500 chars) | 60 | `Policy clause for <PERSON_28aeece9> (PAN <PAN_2e02d7f5>, UPI <UPI_ID_91a436d3>): standard terms apply. Policy ...` |
| 10 | Cross-tenant detokenize (beta-key) | - | 403 Denied (PASS) |
