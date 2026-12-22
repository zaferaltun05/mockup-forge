# MockupForge

<p align="center">
  <img src="assets/logo.svg" alt="MockupForge Logosu" width="120" height="120" />
</p>

**MockupForge**, Python (**Pillow** + **NumPy**) ve yerel **Atelier Photostudio** web arayüzüyle geliştirilmiş %100 çevrimdışı, özgün dosyalara zarar vermeyen bir ürün mockup stüdyosudur. Şeffaf PNG tasarımlarınızı özgün çizilmiş ürün şablonlarına (Tişört, Seramik Kupa, Kanvas Bez Çanta, Açılı Çerçeveli Poster, Dekoratif Yastık) 4 köşeli perspektif homografisi, silindirik eğrilik, kumaş kıvrım yer değiştirme haritası ve parlaklık koruyan ürün renklendirmesiyle uygulayın; Etsy ve Shopify için yüksek çözünürlüklü toplu çıktı alın.

- **İngilizce belge:** [README.md](README.md)
- **Kullanıcı Kılavuzu:** [docs/USER_GUIDE.md](docs/USER_GUIDE.md)
- **Mimari:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **Güvenlik Politikası:** [SECURITY.md](SECURITY.md)

## Özellikler

- **5 Özgün Çizilmiş Ürün Şablonu:** Klasik Pamuklu Tişört, Seramik Kahve Kupası, Kanvas Bez Çanta, Açılı Çerçeveli Poster ve Kare Dekoratif Yastık.
- **4 Köşeli Perspektif Homografisi:** Sürüklenebilir perspektif tutamaçları ve kesin 8 parametreli homografi dönüşümü.
- **Silindirik Eğrilik ve Kumaş Kıvrım Uyumu:** Kupa için silindirik projeksiyon, NumPy çift doğrusal yer değiştirme haritası, Multiply gölge ve Screen parlaklık katmanları.
- **Hizalama, Ölçek, Döndürme ve PNG Şeffaflığı:** Tam RGBA alfa koruması, `contain`/`cover`/`stretch`, hizalama, ölçek ve döndürme.
- **Parlaklık Koruyan Ürün Renklendirme:** Arka plan piksellerine dokunmadan yalnızca ürün maskesi içinde renk değişimi.
- **Önce / Sonra Karşılaştırma Perdesi:** Boş ürün ile son kompozit arasında canlı sürgü.
- **Toplu Üretim Matrisi ve Yüksek Çözünürlüklü Dışa Aktarma:** `N tasarım × M şablon × K renk` matrisini tek ZIP dosyasında üretme; Etsy (`2700×2025`, `2000×2000`), Shopify (`2048×2048`, `1600×2000`) ve 4K (`3000×3000`, `300 DPI`) ön ayarları.
- **Tam EN/TR Dil Desteği ve İki Tema:** %100 anahtar eşitliği testli EN/TR arayüz ve Açık/Koyu tema.

## Ekran Görüntüleri

| Mockup Stüdyosu (Açık · EN · Tişört) | Mockup Stüdyosu (Koyu · TR · Kupa) |
|---|---|
| ![MockupForge Açık EN](docs/screenshots/studio-light-en.png) | ![MockupForge Koyu TR](docs/screenshots/studio-dark-tr.png) |

| Açılı 3B Perspektif Poster |
|---|
| ![MockupForge Poster](docs/screenshots/studio-poster-perspective.png) |

## Hızlı Başlangıç

```bash
pip install -r requirements.txt
python -m mockupforge.server
```
Tarayıcınızda `http://127.0.0.1:47850` adresini açın.

### Piksel Düzeyi Testler ve Paketleme
```bash
python -m pytest -v
python scripts/package.py
```

## Lisans

MIT — bkz. [LICENSE](LICENSE) ve [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
