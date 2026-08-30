# Week 5 — Testing & Evaluation Guide

Bu klasör Phase 3 / Week 5 kilometre taşını tekrar üretilebilir hale getirir. Testler
yalnızca programın çökmediğini değil; doğru kaynağı getirip getirmediğini, kapsam dışı
sorularda fallback kullanıp kullanmadığını, temel cevap değerlerini ve çalışma süresini
de ölçer.

## Test kümesi

`test_cases.json` dört sorgu sınıfı içerir:

| Sınıf | Adet | Beklenen davranış |
|---|---:|---|
| `answerable` | 10 | Beklenen doküman top-3 içinde olmalı ve yanıtta gerekli terimlerin tamamı bulunmalı |
| `unanswerable` | 4 | LLM çağrılmadan standart fallback mesajı dönmeli |
| `edge_empty` | 2 | Boş/whitespace sorgu kontrollü biçimde reddedilmeli |
| `edge_general` | 1 | Sistem ilgili güvenlik bağlamını getirip kısa bir yanıt üretmeli |

Yeni vaka eklemek için benzersiz `id`, sınıf, sorgu, beklenen kaynak dosyaları ve
yanıtta bulunması gereken ayırt edici terimleri ekleyin. Başka bir takımın hazırladığı
sorular aynı JSON biçiminde dosyaya eklenebilir.

```json
{
  "id": "A11",
  "category": "answerable",
  "query": "Question asked by another team",
  "expected_sources": ["expected-document.md"],
  "expected_terms": ["required value", "required action"]
}
```

`expected_terms` içindeki terimlerin tamamı aranır. Çekim eklerini kapsamak için
`evacuat` veya `isolat` gibi anlamlı kökler kullanılabilir. Otomatik terim kontrolü
insan değerlendirmesinin yerine geçmez; rapordaki yakalanmış yanıtlar doğruluk,
anlaşılırlık ve güvenlik açısından ayrıca okunmalıdır.

## Çalıştırma

```bash
# Hızlı retrieval, eşik ve edge-case kontrolü
python3 main.py evaluate --retrieval-only

# Yerel LLM yanıtları dahil tam değerlendirme
python3 main.py evaluate

# Farklı ayarları karşılaştırma
python3 main.py evaluate --top-k 2 --min-score 0.55 --output evaluation/experiment-01
```

`report.md` her sorgunun yanıtını, getirilen kaynakları, similarity skorunu ve süreyi
saklar. `results.json` aynı sonuçları sonraki grafik veya sunum çalışmaları için verir.

## Ölçülen metrikler

- Overall pass rate
- Cevaplanabilir sorgularda beklenen kaynak hit rate
- Cevaplanamaz sorgularda fallback rate
- Ortalama ve P95 retrieval süresi
- Ortalama ve P95 generation süresi
- Üç saniyeyi aşan toplam yanıt sayısı

Süre, sorgunun embedding üretimini ve SQLite brute-force cosine taramasını içerir.
Model yükleme süresi sorgu süresine katılmaz; gerçek uygulamada model oturum boyunca
bellekte kalır.

## Yapılan iyileştirmeler

1. `0.50` similarity confidence gate eklendi. Mevcut test kümesinde cevaplanabilir en
   düşük skor `0.6158`, kapsam dışı en yüksek skor `0.3823` olarak ölçüldü.
2. Embedding'ler SQLite'ta önceden saklanıyor; sorgu sırasında belgeler yeniden
   vektörleştirilmiyor.
3. `E04` ve `DOC-IP-003` gibi kesin tanımlayıcılar için semantic adaylar exact-match
   ile yeniden sıralanıyor ve yalnızca ilgili Markdown bölümü prompta veriliyor.
4. Küçük modelin tutarlılığı için `temperature=0`, `random_seed=42` ve
   `max_tokens=256` kullanılıyor.
5. Prompt, kesin sayıları, aralıkları, süreleri ve zorunlu eylemleri koruyacak şekilde
   kısa bir extraction talimatına dönüştürüldü.
6. Kaynaklar LLM'in keyfî biçimlendirmesine bırakılmadan retrieval sonucundan doğrudan
   kullanıcıya gösteriliyor.

## Son doğrulanan sonuç

`evaluation/latest/report.md` içindeki tam Foundry Local koşusu:

| Metrik | Sonuç |
|---|---:|
| Toplam test | 17/17 geçti |
| Beklenen kaynak hit rate | %100 |
| Kapsam dışı fallback rate | %100 |
| Ortalama retrieval | 70.96 ms |
| P95 retrieval | 225.95 ms |
| Ortalama generation | 1068.95 ms |
| P95 generation | 2028.03 ms |
| 3 saniyeyi aşan yanıt | 0 |

## Sınırlamalar

- Sonuçlar 20 kısa İngilizce teknik belge ve 17 kontrollü sorgu için geçerlidir.
- Donanım, model varyantı ve arka plan yükü performans sürelerini değiştirebilir.
- Brute-force cosine araması küçük veri kümesi için uygundur; büyük koleksiyonlarda
  özel bir vector index/database gerekir.
- Gaz prosedürleri eğitim/demonstrasyon içeriğidir; gerçek saha güvenlik talimatının
  yerine kullanılmamalıdır.
- Otomatik anahtar terim kontrolünden sonra bile güvenlik açısından insan incelemesi
  yapılmalıdır.
- Yukarıdaki ölçümler macOS koşusuna aittir. Windows/WinML teslim kanıtı,
  `scripts/verify-windows.ps1` gerçek bir Windows makinede çalıştırıldıktan sonra
  `evaluation/windows/<UTC-zaman>/` altında oluşur.
