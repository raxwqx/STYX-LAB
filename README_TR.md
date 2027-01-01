<div align="center">
  <img src="assets/hero.svg" alt="STYX-LAB — yerel odaklı HTTP güvenlik başlıkları laboratuvarı" width="100%">
</div>

<div align="center">

[English](README.md) &nbsp;·&nbsp; **Türkçe**

[![tests](https://img.shields.io/github/actions/workflow/status/raxwqx/STYX-LAB/tests.yml?branch=main&style=flat-square&label=tests&labelColor=14243A&color=1F3A5F&logo=githubactions&logoColor=F2E8D5)](https://github.com/raxwqx/STYX-LAB/actions/workflows/tests.yml)
[![ci](https://img.shields.io/github/actions/workflow/status/raxwqx/STYX-LAB/tests.yml?branch=main&style=flat-square&label=ci&labelColor=14243A&logo=githubactions&logoColor=F2E8D5)](https://github.com/raxwqx/STYX-LAB/actions/workflows/tests.yml)
[![release](https://img.shields.io/github/v/release/raxwqx/STYX-LAB?style=flat-square&labelColor=14243A&color=F2E8D5&logo=github&logoColor=14243A)](https://github.com/raxwqx/STYX-LAB/releases)
[![python](https://img.shields.io/badge/python-3.11%2B-F2E8D5?style=flat-square&labelColor=14243A&logo=python&logoColor=14243A)](pyproject.toml)
[![license](https://img.shields.io/badge/license-MIT-F2E8D5?style=flat-square&labelColor=14243A&logo=opensourceinitiative&logoColor=14243A)](LICENSE)

</div>

---

> Bir öğleden sonrada okuyabileceğiniz bir güvenlik başlıkları laboratuvarı.
>
> ◆ &nbsp;Container yok. Beş Python modülü ve standart kütüphane.
> ◆ &nbsp;Dış hedef yok. Her istek `127.0.0.1` adresine gider.
> ◆ &nbsp;Gizli kontrol yok. Dokuz kontrol, sekiz bulgu, her değer yazılı.
> ◆ &nbsp;Ağ gerekmez. Çevrimdışı CSP X-Ray 12 sondası derecelendirir ve politikanızı denetler.

<div align="center">
  <img src="assets/demo.gif" alt="Gerçek bir terminal kaydı: weak profili açılıyor, başlıklar inceleniyor ve dereceli rapor medium eşiğini tetikliyor" width="880">
</div>

<div align="center"><sub>GIF bir mock-up değil. CLI'nın kendi çıktısından <code>tools/make_assets.py</code> ile üretildi.</sub></div>

---

## Nedir?

STYX-LAB sıfırdan yazılmış bir HTTP güvenlik başlıkları laboratuvarıdır. Aynı
sayfayı üç profilde sunar, yanıtı başlık başlık gezer, gördüğü her değeri
derecelendirir, Content-Security-Policy kararlarını çevrimdışı CSP X-Ray ile
simüle eder ve kanıtı JSON ile Markdown olarak yazar.

Amaç üretim sınıfı bir tarayıcıyla yarışmak değil. Amaç, profilden sunucuya,
kontrolden derecelendirmeye, X-Ray'den rapora kadar tüm döngünün beş modüle
sığması ve hepsini denetleyebilmeniz.

<div align="center">
  <a href="https://raxwqx.github.io/STYX-LAB/">
    <img src="assets/pipeline.svg" alt="Değerlendirme akışı: profil, yerel sunucu, başlık incelemesi, derecelendirmeli dokuz kontrol, JSON ve Markdown raporları" width="100%">
  </a>
</div>

<div align="center"><sub>Aşamalar sırayla ve yerel olarak çalışır. Alttaki not, çıktıyı yayınlanabilir kılan kısımdır.</sub></div>

<div align="center"><sub><a href="https://raxwqx.github.io/STYX-LAB/">canlı akışı açın</a> &#183; bir aşamaya tıklayınca kodu ve onu çalıştıran komut görünür</sub></div>

<div align="center"><sub><a href="docs/ARCHITECTURE.md">mimari notlarını okuyun</a> &#183; her aşama bir modül</sub></div>

<div align="center">
  <img src="assets/divider.svg" alt="" width="100%">
</div>

## Kurulum

STYX-LAB saf Python bir pakettir; derlenecek bir şey ve çalışma zamanı
bağımlılığı yoktur. Python 3.11 veya üstü. Sunucu yalnızca standart
kütüphaneyi kullanır; CI Linux üzerinde Python 3.11, 3.12 ve 3.13 ile çalışır.

**Kaynaktan** (düzenlenebilir, test paketi dahil):

```console
$ git clone https://github.com/raxwqx/STYX-LAB
$ cd STYX-LAB
$ python3 -m venv .venv && . .venv/bin/activate
$ pip install -e .
$ styx-lab
```

`styx-lab` terminal kontrol panelini açar. Kurulum yapmadan bir klonda
`python3 lab/tui.py` aynı işi yapar. Laboratuvarın kendisi kurulum gerektirmez:
`python3 lab/web/security_headers_lab.py` doğrudan klondan çalışır.

---

## Hızlı başlangıç

```console
$ python3 lab/web/security_headers_lab.py --profile secure --port 8766
STYX-LAB 1.2.1 | profile=secure
STYHQ local node: http://127.0.0.1:8766/
Press Ctrl+C to stop.
```

İkinci bir terminalde sunucunun gerçekten gönderdiği başlıkları okuyun:

```console
$ curl -sI 127.0.0.1:8766 | grep -E 'HTTP|Server|Content-Security|X-Frame|Referrer'
HTTP/1.0 200 OK
Server: STYX-LAB/1.2.1
Content-Security-Policy: default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'
Referrer-Policy: strict-origin-when-cross-origin
X-Frame-Options: DENY
```

Ardından çalışan profili değerlendirin:

```console
$ python3 -m lab.report --port 8766
Assessment result: PASS
Header findings: 0
Fail-on: none
JSON report: reports/latest-assessment.json
Markdown report: reports/latest-assessment.md
```

Yönlendirmeler reddedilir: başıboş bir yerel hizmet, değerlendirmeyi (veya
kontrol panelinin sağlık sorgusunu) başka bir hedefe sektiremez.

Asıl ilginç koşu `weak` profili. Her başlık mevcut olduğu için yalnızca varlığa
bakan bir kontrol temiz görünür:

```console
$ python3 lab/web/security_headers_lab.py --profile weak --port 8767
STYX-LAB 1.2.1 | profile=weak
STYHQ local node: http://127.0.0.1:8767/
Press Ctrl+C to stop.
```

```console
$ python3 -m lab.report --port 8767 --fail-on medium
error: --fail-on medium: findings at or above 'medium' severity were detected
Assessment result: PASS
Header findings: 8
Fail-on: medium
JSON report: reports/latest-assessment.json
Markdown report: reports/latest-assessment.md
$ echo $?
1
```

Eşik tetiklendiğinde rapor yine de yazılır; böylece kanıt, başarısız koşuya
rağmen korunur.

---

## CSP X-Ray (1.2.0'da yeni)

X-Ray, tarayıcının somut bir istek için sorduğu soruyu yanıtlar: politika bu
isteğe izin verir mi, engeller mi, hangi yönerge uygulanır ve neden? Saf,
çevrimdışı bir CSP3 karar ve denetim motorudur; [`lab/xray.py`](lab/xray.py)
içinde yaşar. Hiçbir ağ isteği yapmaz ve yalnızca standart kütüphaneyi kullanır.

```console
$ python3 -m lab.xray --profile weak --fail-on medium
STYX-LAB 1.2.1 // CSP X-RAY
Policy: default-src * 'unsafe-inline' 'unsafe-eval'; object-src *
...
Attack probes blocked: 1/8 (grade F)
Policy audit findings: 5
...
error: --fail-on medium: policy findings at or above 'medium' severity were detected
$ echo $?
1
```

Kendi politikanızı deneyin veya tek bir soru sorun:

```console
$ python3 -m lab.xray --policy "default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
$ python3 -m lab.xray --profile secure --test script:https://evil.example/x.js
$ python3 -m lab.xray --report reports/latest-assessment.json --json
```

Neler yapar:

- **Tarayıcı tarzı eşleştirme.** `'self'`, `*`, şema kaynakları (`https:`,
  `data:`), host jokerleri (`*.example.com`), portlar, yollar, `'none'`,
  `'unsafe-inline'`, `'unsafe-eval'`, nonce'lar, hash'ler ve `'strict-dynamic'`
  CSP3 anlamıyla değerlendirilir; örneğin şema yükseltmesi ve bir nonce, hash
  veya `'strict-dynamic'` varken `'unsafe-inline'`ın yok sayılması.
- **Yönerge geri dönüş zincirleri.** İstekler gerçek geri dönüş sırasıyla
  çözülür; `base-uri`, `form-action` ve `frame-ancestors` `default-src`ten
  devralmaz. Yinelenen yönergelerde tarayıcılar gibi ilk kopya geçerlidir.
- **Deterministik sondalar.** Sekiz saldırı sondası (satır içi betik, eval,
  uzak betik, `data:` betiği, satır içi stil, sızdırma fetch isteği, kötü iframe
  ve `<base>` kaçırma) ile dört uyumluluk sondası. Not (`A+`–`F`) yalnızca kaç
  saldırı sondasının engellendiğine göre verilir.
- **Politika denetimi.** Joker kaynaklar, eksik `default-src`/`base-uri`/
  `frame-ancestors`, `'unsafe-inline'`/`'unsafe-eval'`, kısa veya geçersiz
  nonce'lar, `data:`/`blob:` betikleri, düz HTTP kaynakları, birlikte kullanılan
  `'none'`, `'strict-dynamic'` altında eski kaynaklar, yinelenen ve boş
  yönergeler için önem sıralı bulgular.
- **Laboratuvarın her yerinde.** `lab.report` tam X-Ray sonucunu
  `report["xray"]` olarak ekler ve Markdown raporuna sondaları ve denetim
  bulgularını içeren bir "CSP X-Ray" bölümü koyar. Terminal kontrol paneli bunu
  `[7]` seçeneğiyle sunar; GitHub Pages sitesinde önceden hesaplanmış X-Ray
  verisiyle beslenen etkileşimli bir bölüm vardır.

Seçenekler: `--policy`, `--policy-file`, `--profile {baseline,secure,weak}`,
`--report DOSYA`, `--origin URL`, `--test ACTION[:VALUE]`, `--json` ve
`--fail-on {none,low,medium,high,critical}`. Kurulumda `styx-lab-xray` konsol
betiği de gelir.

Kapsam: X-Ray bir öğretim ve inceleme modelidir, tarayıcı motoru değildir.
JavaScript çalıştırmaz, HTML ayrıştırmaz, script gadget'ları bulmaz veya gerçek
tarayıcı testlerinin yerini almaz; notu evrensel bir politika puanı değildir.

---

## Beş başlık

| Başlık | `secure` değeri | `weak` değeri |
|:--|:--|:--|
| `Content-Security-Policy` | `default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'` | `default-src * 'unsafe-inline' 'unsafe-eval'; object-src *` |
| `X-Content-Type-Options` | `nosniff` | `sniff` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | `unsafe-url` |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=()` | `camera=*, microphone=*, geolocation=*` |
| `X-Frame-Options` | `DENY` | `ALLOWALL` |

`baseline` profili beşini de göndermez. Üç profil de `Cache-Control: no-store`
gönderir. `weak` değerleri eğitim malzemesidir; asla dağıtım şablonu değildir.

Profil tablosunun tamamı
[`lab/web/security_headers_lab.py`](lab/web/security_headers_lab.py) içinde,
derecelendirme kuralları ise [`lab/headers.py`](lab/headers.py) içinde.

---

## Dereceli bulgular

Başlığın var olması, doğru olduğu anlamına gelmez. Tam eşleşme kontrolleri
laboratuvarın tanımlı profil gibi davranıp davranmadığını sorar; derecelendirici
ise tanımlı değerlerin güvenli olup olmadığını. `weak` profiline karşı gerçek bir
koşunun ürettiği bulgular:

| Önem | Başlık | Bulgu |
|:--|:--|:--|
| **HIGH** | `Content-Security-Policy` | CSP, `default-src` ve `object-src` içinde her kaynağa (`*`) izin veriyor |
| **MEDIUM** | `X-Frame-Options` | X-Frame-Options geçersiz bir değer taşıyor: `ALLOWALL` |
| **MEDIUM** | `Referrer-Policy` | Referrer-Policy `unsafe-url` kullanıyor ve tam URL'leri sızdırıyor |
| **LOW** | `X-Content-Type-Options` | X-Content-Type-Options `nosniff` değil, `sniff` |

Toplam sekiz bulgu: **1 HIGH, 5 MEDIUM, 2 LOW**. `secure` profili hiç bulgu
üretmez. Her bulgu etkilenen başlığı, kısa bir açıklamayı ve düzeltme ipucunu
taşır.

Dikkat edilmesi gereken iki şey:

- **`PASS` güvenli demek değildir.** `weak` profili dokuz kontrolün hepsinden
  geçer ve yine de sekiz bulgu üretir. Kontroller tanımlı profili doğrular;
  bulgular o profilin neden üretime asla gitmemesi gerektiğini anlatır.
- **`--fail-on` kapıdır.** Bulgular, siz istemedikçe çıkış kodunu değiştirmez.
  `--fail-on medium` weak profilde `1` ile çıkar ve JSON ile Markdown raporları
  yine de yazılır.

| Durum | Anlamı |
|:--|:--|
| `PASS` | Laboratuvar tanımlı profiliyle eşleşti |
| `FAIL` | Bir veya daha fazla kontrol eşleşmedi |
| `UNAVAILABLE` | Yerel yanıt alınamadı veya ayrıştırılamadı |

---

## Dürüstlük bölümü

Güvenlik araçları iddialı cümleleri sever. Bu laboratuvarın yapmadıklarının
tam listesi:

- **Dış tarama yok.** Sunucu `127.0.0.1` üzerine bağlanır; rapor yalnızca bu
  loopback adresiyle konuşur. Hiçbir ana bilgisayar adı çözülmez.
- **Üretim denetimi yok.** `PASS`, yerel laboratuvarın tanımlı gibi
  davrandığını doğrular. Gerçek bir uygulama hakkında hiçbir şey söylemez.
- **Kimlik doğrulama, TLS veya uygulama mantığı yok.** Bu bir başlık
  laboratuvarı, web çatısı değil.
- **Güvenli `weak` profili yok.** `weak` bilerek güvensizdir. Asla dağıtmayın
  ve değerlerini gerçek bir şeye kopyalamayın.
- **Evrensel sertleştirme temeli yok.** `secure` değerleri eğitim değerleridir.
  Gerçek bir dağıtım kendi politikasını ve kendi incelemesini gerektirir.
- **Özel rapor yok.** Raporlar hedef ve ortam bilgisi içerir. Yayınlamadan önce
  okuyun.
- **Tarayıcı veya exploit aracı yok.** Payload motoru, fuzzing ve hedef keşfi
  yoktur.
- **Tarayıcı motoru yok.** CSP X-Ray kaynak listesi eşleştirmesini modeller ve
  politika yapısını denetler. Betik çalıştırmaz, HTML ayrıştırmaz veya gerçek
  tarayıcı testlerinin yerini almaz.

Bir iddia bu README'de veya [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
içinde yoksa laboratuvar o iddiayı yapmıyor.

---

## Dizin yapısı

```text
STYX-LAB/
  lab/
    headers.py                  kontroller, derecelendirme, özetler
    report.py                   JSON + Markdown kanıtı
    tui.py                      terminal kontrol paneli
    xray.py                     çevrimdışı CSP X-Ray motoru, sondalar ve denetim
    web/security_headers_lab.py yerel HTTP sunucusu ve profiller
  tests/                        101 birim ve entegrasyon testi
  tools/make_assets.py          gerçek çıktıdan hero, pipeline, GIF ve MP4
  tools/make_site.py            gerçek kaynaktan docs/index.html
  assets/                       hero, pipeline, demo, divider, logo
  docs/                         mimari, metodoloji, senaryolar, canlı akış
  .github/workflows/tests.yml   Python 3.11–3.13 CI
  .github/workflows/pages.yml   docs/ klasörünü GitHub Pages'e yayınlar
  CHANGELOG.md
  CONTRIBUTING.md
  ROADMAP.md
  SECURITY.md
```

---

## Sorular

Bir profil, yanlış görünen bir bulgu veya yeni bir senaryo fikri için
[Issues](https://github.com/raxwqx/STYX-LAB/issues) açın. İşletim sisteminizi,
Python sürümünüzü, tam komutu ve çıktıyı ekleyin.

---

## Geliştirme

```console
$ python3 -m unittest discover -s tests -v   # 101 test
$ python3 -m compileall -q lab tests
$ python3 tools/make_assets.py               # pillow + ffmpeg gerekir
$ python3 tools/make_site.py                 # docs/index.html yeniden üretilir
```

Bu depodaki her sonuç, bu depodaki kod tarafından üretildi. Yer tutucu ekran
görüntüsü ve uydurma süre yok. Görsel betiği gerçek laboratuvarı başlatır,
gerçek çıktıyı yakalar ve durdurur. Akış sayfası kod parçalarını çalışan
modüllerden `inspect` ile çeker; `docs/index.html` güncel değilse CI düşer.

Pull request açmadan önce [CONTRIBUTING.md](CONTRIBUTING.md) dosyasını okuyun.
Deneyleri yerel ve tekrarlanabilir tutun, yeni davranış için test ekleyin ve
kimlik bilgilerini ya da özel verileri asla commit etmeyin.

---

## Lisans

MIT. Bkz. [LICENSE](LICENSE).
