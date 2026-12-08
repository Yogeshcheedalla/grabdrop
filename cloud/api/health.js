import { cors } from "./_shared.js";

export default function handler(req, res) {
  cors(res);
  if (req.method === "OPTIONS") return res.status(204).end();
  return res.status(200).json({ ok: true, service: "grabdrop-relay" });
}
