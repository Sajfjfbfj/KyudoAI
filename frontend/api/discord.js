export default async function handler(req, res) {
  if (req.method !== 'POST') {
    return res.status(405).json({ ok: false, detail: 'Method not allowed' });
  }
  const url = (process.env.FEEDBACK_WEBHOOK_URL || '').trim();
  if (!url || !url.startsWith('https://')) {
    return res.status(200).json({ ok: false, detail: 'Vercel側の FEEDBACK_WEBHOOK_URL が未設定です' });
  }
  const { category = 'その他', username = 'user', contact = '', message = '' } = req.body || {};
  if (!String(message).trim()) {
    return res.status(400).json({ ok: false, detail: 'Empty message' });
  }
  const lines = [`📮 YUMIQA 新しいフィードバック [${category}]`, `ユーザー: ${username}`];
  if (contact) lines.push(`連絡先: ${contact}`);
  lines.push('', String(message).trim());
  const text = lines.join('\n').slice(0, 1900);
  const payload = url.includes('slack.com') ? { text } : { content: text };

  try {
    const resp = await fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
      },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) {
      return res.status(200).json({ ok: false, detail: `HTTP ${resp.status}` });
    }
    return res.status(200).json({ ok: true });
  } catch (err) {
    return res.status(200).json({ ok: false, detail: String(err?.message || err) });
  }
}
