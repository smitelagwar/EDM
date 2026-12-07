# Sıralı eylemlerde sonuç doğrulama

CLI `edm seq --steps` ve MCP `run_sequence` için bir adımın `expect` alanı, eylem gönderildikten sonra EDM'nin uygulamada hangi durumu arayacağını belirtir. EDM sonraki adıma geçmeden önce koşulun sağlanmasını bekler.

```json
[
  {
    "tool": "press_keys",
    "args": {"keys": "ctrl+o"},
    "expect": {"kind": "window", "query": "class:#32770", "timeout_s": 5}
  }
]
```

Örnekte doğru uygulama önceden odakta olmalıdır. Birden fazla dosya diyaloğu açıksa daha belirgin bir başlık veya pencere kimliği kullan.

| Koşul | Alanlar | Doğrulama |
| --- | --- | --- |
| `window` | `query` | Pencere seçicisine uyan, simge durumuna küçültülmemiş görünür bir pencere var. |
| `window_gone` | `query` | Seçiciye uyan görünür bir pencere kalmadı. |
| `text` | `query`, isteğe bağlı `target` | OCR, seçilen bölgede istenen metni buldu. Varsayılan hedef `screen`. |
| `value` | `target`, `query`, `value` | `window:<seçici>` hedefinde `query` ile verilen UI Automation kimliğine sahip tek alanın değeri `value` ile bire bir eşleşti. |

`timeout_s` varsayılan 10 saniyedir ve `0 < timeout_s <= 60` aralığındadır. Başarıda `details.steps[i].verification`, gözlenen koşulu ve `matched: true` değerini verir. `details.last_completed_index` sıfır tabanlıdır. Hiçbir adım tamamlanmadıysa değeri `null` olur.

Koşul sağlanmazsa EDM, gönderilmiş eylemi `action_state: "sent"` olarak raporlar ve diziyi durdurur. Uygulamanın güncel durumunu okuyup yalnızca eksik adımlarla devam et. Pencerenin taşınması sonucu gözlem geçersizleşirse EDM güncel gözlemi almaya çalışır. Yeni gözlem varsa hedefi yeniden seçebilirsin.
