# Foundry Local RAG Assistant — Phase 2–3

Bu proje, belgeleri Foundry Local embedding modeliyle vektörleştirir, metin
parçalarıyla birlikte SQLite'ta saklar ve kullanıcı sorgusu için cosine similarity
ile en ilgili parçaları getirir. Tüm model çalışması yereldir.

Depoda aynı bilgi tabanını kullanan iki çalışma biçimi bulunur:

- Kök dizindeki Python CLI; Foundry Local embedding modeli, SQLite ve cosine
  similarity ile ödevde istenen ingestion/retrieval/evaluation hattını uygular.
- `local-rag/` dizinindeki web uygulaması; Express, SQLite, TF-IDF retrieval ve
  Foundry Local ile tarayıcıdan kullanılabilen sunum arayüzünü sağlar.

```bash
git clone https://github.com/Salimceg/Microsoft.Rag.git
cd Microsoft.Rag
```

## Kurulum

Microsoft Learn öğreticisinde belirtildiği gibi Python 3.11+ ve en az 8 GB RAM
gereklidir. Windows'ta `foundry-local-sdk-winml`, macOS/Linux'ta ise aynı API'yi
sunan `foundry-local-sdk` kullanılır. `requirements.txt` doğru paketi işletim
sistemine göre otomatik seçer:

```bash
python3 -m pip install -r requirements.txt
```

Windows sekmesindeki komutun doğrudan karşılığı:

```powershell
py -m pip install foundry-local-sdk-winml openai
```

> `foundry-local-sdk-winml` ve `foundry-local-sdk` paketlerini aynı ortamda birlikte
> kurmayın; ONNX Runtime bağımlılıkları çakışır.

İlk model indirmeleri tamamlandıktan sonra uygulama internet bağlantısı olmadan
çalışabilir.

## Kullanım

Varsayılan bilgi tabanı `local-rag/docs` içindeki `.md` ve `.txt` dosyalarıdır.

```bash
# 1. Belgeleri parçala, embedding üret ve data/rag.db içine kaydet
python3 main.py ingest

# 2. Veritabanındaki belge/parça sayılarını doğrula
python3 main.py stats

# 3. LLM çağırmadan retrieval sonucunu test et
python3 main.py search "Gaz kaçağında ilk olarak ne yapılmalı?" --top-k 3

# 4. Retrieval + yerel LLM ile soru-cevap başlat
python3 main.py chat --top-k 3

# Tek bir soruyu yanıtla ve kapan (otomasyon/kanıt koşuları için)
python3 main.py chat --question "What action is required when a gas leak reading exceeds 20% LEL?"
```

Ortak seçenekler alt komuttan önce yazılır:

```bash
python3 main.py --db data/deneme.db --embedding-model qwen3-embedding-0.6b ingest --docs local-rag/docs
```

Yeniden `ingest` çalıştırmak mevcut indeksi tek transaction içinde yeniler; böylece
eklenen veya değiştirilen belgeler veritabanına yansır. Embedding'ler SQLite'ta JSON
metni olarak saklanır. Küçük veri kümesi için sorgu sırasında tüm vektörler okunur ve
cosine similarity ile sıralanır. `E04` veya `DOC-IP-003` gibi kesin tanımlayıcılar
içeren sorgularda, semantic adaylar exact-match ile yeniden sıralanır; bu sayede doğru
kodun bulunduğu chunk benzer metinli fakat farklı kodlardan önce gelir.

## Test

Testler model indirmeden sahte/deterministik bir embedding istemcisi kullanır:

```bash
python3 -m unittest discover -s test -v
```

Web uygulaması testleri:

```bash
cd local-rag
npm install
npm test
```

## Web arayüzünü çalıştırma

Sunum için hızlı profil, daha küçük `qwen2.5-0.5b` modeli ve kısa yanıt sınırları
kullanır:

```bash
cd local-rag
npm install
npm run ingest
npm run present
```

Ardından `http://127.0.0.1:3000` adresini açın. Standart profil için `npm start`
kullanılabilir. Model ilk çalıştırmada indirildiği için ilk açılış daha uzun sürebilir;
sonraki çalıştırmalar yerel model önbelleğini kullanır.

## Week 5 — Sistem değerlendirmesi

Hazır test kümesi 10 cevaplanabilir, 4 kapsam dışı, 2 boş ve 1 genel sorgu içerir.
Önce yalnızca retrieval/fallback davranışını, ardından tam RAG yanıtlarını test edin:

```bash
python3 main.py evaluate --retrieval-only
python3 main.py evaluate
```

Sonuçlar hem okunabilir Markdown hem de makinece işlenebilir JSON olarak yazılır:

- `evaluation/latest/report.md`: test matrisi, yanıtlar, süreler ve bulgular
- `evaluation/latest/results.json`: ham metrikler ve yakalanan çıktılar

Başarısız testte sıfırdan farklı süreç kodu gereken CI kullanımı:

```bash
python3 main.py evaluate --fail-on-error
```

Son doğrulanan yerel koşu: 17/17 test, %100 beklenen kaynak bulma, %100 kapsam dışı
fallback, 70.96 ms ortalama retrieval ve 1.07 saniye ortalama yanıt üretimi.
Test yaklaşımı ve sınırlamalar [evaluation/README.md](evaluation/README.md) içinde
açıklanmıştır.

### Windows / WinML teslim doğrulaması

Teslim Windows'ta gösterilecekse PowerShell'i proje kökünde açıp şu betiği çalıştırın:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\verify-windows.ps1
```

Betik yalnızca gerçek Windows üzerinde çalışır; macOS/Linux koşusunu özellikle
reddeder. Ayrı bir `.venv-winml` oluşturur, yalnızca `foundry-local-sdk-winml`
paketinin kurulu olduğunu doğrular ve temiz bir SQLite dosyası üzerinde gerçek
`ingest`, `search` ve tek-soruluk `chat` testlerini sırayla çalıştırır. Sonuçlar
`evaluation/windows/<UTC-zaman>/report.md`, `summary.json` ve üç ayrı komut günlüğü
olarak saklanır. İlk koşuda paketlerin ve modellerin indirilmesi için internet gerekir;
sonraki koşularda `-SkipInstall` kullanılabilir.

Temel dosyalar:

- `rag_pipeline.py`: chunking, batch embedding, SQLite ve `get_top_chunks()`
- `main.py`: `ingest`, `stats`, `search` ve `chat` komutları
- `test/test_rag_pipeline.py`: veri hattı birim testleri
- `rag_evaluation.py`: Week 5 işlevsel, doğruluk ve performans ölçümü
- `evaluation/test_cases.json`: tekrar çalıştırılabilir değerlendirme soruları
- `local-rag/src/present.js`: düşük gecikmeli web sunum profili
- `local-rag/public/index.html`: yerel sohbet arayüzü

## Esas alınan Microsoft öğreticisi

[Tutorial: Build a RAG application — Foundry Local (Windows)](https://learn.microsoft.com/en-us/azure/foundry-local/tutorials/tutorial-build-rag-app?tabs=windows)

Öğreticideki `qwen3-embedding-0.6b`, batch `generate_embeddings`, cosine similarity,
top-K retrieval, `qwen2.5-0.5b`, grounded system prompt, streaming chat ve model unload
akışı korunmuştur. Ödev gereği bellek içindeki doküman/vektör listesi SQLite ile
kalıcı hale getirilmiştir.
