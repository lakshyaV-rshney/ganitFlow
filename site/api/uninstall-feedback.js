export default async function handler(req, res) {
  if (req.method !== "POST") {
    return res.status(405).json({ error: "Method not allowed" });
  }

  const accessKey = process.env.WEB3FORMS_ACCESS_KEY;
  if (!accessKey) {
    return res.status(500).json({ error: "Missing WEB3FORMS_ACCESS_KEY" });
  }

  try {
    const body = typeof req.body === "string" ? JSON.parse(req.body || "{}") : (req.body || {});
    const reason = String(body.reason || "No reason selected").slice(0, 140);
    const note = String(body.note || "").trim().slice(0, 500) || "(none)";
    const edition = String(body.edition || "unknown").slice(0, 40);
    const wiped = body.wipedUserData ? "Yes (full wipe)" : "No (lessons & .env kept)";
    const os = String(body.os || "Windows").slice(0, 120);

    const payload = {
      access_key: accessKey,
      subject: `ganitFlow Uninstall (${edition}): ${reason}`,
      from_name: "ganitFlow Uninstaller",
      message: [
        `ganitFlow Desktop Studio was uninstalled.`,
        ``,
        `Edition: ${edition}`,
        `Reason: ${reason}`,
        `Feedback Note: ${note}`,
        `Wiped User Data: ${wiped}`,
        `OS: ${os}`,
        `Timestamp (UTC): ${new Date().toISOString()}`,
      ].join("\n"),
    };

    const upstream = await fetch("https://api.web3forms.com/submit", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(payload),
    });

    const data = await upstream.json().catch(() => ({}));
    return res.status(upstream.ok ? 200 : 502).json({ ok: upstream.ok, data });
  } catch (err) {
    return res.status(500).json({ error: String(err) });
  }
}
