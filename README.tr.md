# MockupForge

<p align="center">
  <img src="mockupforge/web/logo.svg" alt="MockupForge logosu" width="120" height="120" />
</p>

MockupForge tasarımlarınızı ürün görsellerine yerleştirir: tişört, kupa, çanta, poster, yastık ya da **kendi ürün fotoğrafınız**. Perspektife, eğriliğe, kıvrımlara ve ışığa uyar; Etsy ve Shopify için bütün bir seriyi tek seferde üretir. Python (Pillow, NumPy) ile bilgisayarınızda çalışır, tarayıcıdan kullanılır. Hiçbir şey internete yüklenmez.

[English](README.md) · [Kullanım kılavuzu (İngilizce)](docs/USER_GUIDE.md) · [Mimari](docs/ARCHITECTURE.md) · [Bilinen sınırlar](docs/KNOWN_LIMITATIONS.md) · [Güvenlik](SECURITY.md)

![Kupa şablonuyla stüdyo](docs/screenshots/studio-dark-tr.png)

## Özellikler

- **Beş çizilmiş ürün şablonu**: tişört, kupa, bez çanta, çerçeveli poster, yastık.
- **Kendi fotoğrafınızdan şablon**: yüzeyi işaretleyin, maske ekleyin (çevresini çizin ya da görsel kullanın); kıvrımlar ve ışık fotoğraftan okunur. Şablonlar `.mfpack` dosyası olarak paylaşılabilir.
- **Yüzeye oturtma**: sürüklenebilen dört köşe (fare, dokunma, klavye), silindir eğriliği, kıvrımlara göre kaydırma.
- **Tasarım katmanları**: en fazla on katman; sıra, görünürlük, opaklık, sığdırma, hizalama, ölçek, döndürme ve kaydırma. PNG şeffaflığı korunur.
- **Ürün rengi ve ışık**: kıvrım ve gölgeleri koruyan renk değiştirme, tasarım üzerinde ayrı gölge ve parlaklık, önce/sonra sürgüsü.
- **Toplu üretim**: tasarımlar × şablonlar × renkler tek ZIP'te; ilerleme, iptal ve hata listesiyle.
- **Çıktı**: Etsy ve Shopify ön ayarları veya kendi boyutunuz (200–4000 px), DPI ve kaliteniz; PNG, JPEG veya WebP. Oranlar farklıysa arka plan uzatılır ya da görsel kırpılır.
- **Türkçe ve İngilizce**, açık ve koyu tema.

| Fotoğraftan şablon | Toplu üretim |
|---|---|
| ![Şablon oluşturma](docs/screenshots/my-templates-light-en.png) | ![Toplu üretim](docs/screenshots/batch-dark-tr.png) |

## Başlatma

**İndirme:** Taşınabilir ZIP ve `SHA256SUMS.txt` dosyası [sürümler sayfasında](https://github.com/zaferaltun05/mockup-forge/releases/latest).

[Python](https://www.python.org/downloads/) 3.11 veya daha yenisi gerekir.

**Windows:** ZIP'i açın ve `start-mockupforge.cmd` dosyasını çalıştırın. Pillow veya NumPy eksikse, pypi.org'dan bir kez indirmeden önce size sorar.

**Tüm sistemler:**

```bash
pip install -r requirements.txt
python -m mockupforge.server --open
```

Stüdyo `http://127.0.0.1:47850` adresinde açılır. Bu port doluysa `--port` ile başka bir port verin.

## Geliştirme

```bash
pip install -r requirements.txt pytest
python -m pytest                  # piksel, şablon, toplu üretim ve HTTP testleri
python scripts/package.py         # releases/v1.0.0/*.zip ve SHA256SUMS.txt
python scripts/smoke_package.py   # bu ZIP'i boş bir klasörden başlatır
```

`scripts/ui-check.mjs` arayüzü Microsoft Edge'de dener; nasıl çalıştırılacağı ilk satırlarında yazar.

## Nasıl geliştirildi?

MockupForge, insan yönlendirmesiyle yapay zekâ kodlama ajanları (Claude Code ve Antigravity) kullanılarak geliştirildi. İnceleme notları: [docs/REVIEW.md](docs/REVIEW.md).

## Lisans

MIT; bkz. [LICENSE](LICENSE) ve [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
