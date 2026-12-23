export default async function handler(req, res) {
  if (req.method !== "POST") {
    return res.status(405).json({ error: "Method not allowed" });
  }

  const apiKey = process.env.RESEND_API_KEY;
  if (!apiKey) {
    return res.status(500).json({ error: "Missing RESEND_API_KEY" });
  }

  try {
    const body = typeof req.body === "string" ? JSON.parse(req.body || "{}") : (req.body || {});
    const reason = String(body.reason || "No reason selected").slice(0, 140);
    const note = String(body.note || "").trim().slice(0, 500) || "(none)";
    const edition = String(body.edition || "unknown").slice(0, 40);
    const wiped = body.wipedUserData ? "Yes (full wipe)" : "No (lessons & .env kept)";
    const os = String(body.os || "Windows").slice(0, 120);

    const text = [
      "ganitFlow Desktop Studio was uninstalled.",
      "",
      `Edition: ${edition}`,
      `Reason: ${reason}`,
      `Feedback Note: ${note}`,
      `Wiped User Data: ${wiped}`,
      `OS: ${os}`,
      `Timestamp (UTC): ${new Date().toISOString()}`,
    ].join("\n");

    const upstream = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${apiKey}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        from: "ganitFlow Uninstaller <onboarding@resend.dev>",
        to: ["creativelakshya.1@gmail.com"],
        subject: `ganitFlow Uninstall (${edition}): ${reason}`,
        text,
      }),
    });

    const data = await upstream.json().catch(() => ({}));
    return res.status(upstream.ok ? 200 : 502).json({ ok: upstream.ok, data });
  } catch (err) {
    return res.status(500).json({ error: String(err) });
  }
}
