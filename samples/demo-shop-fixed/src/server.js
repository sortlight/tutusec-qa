import express from "express";
import jwt from "jsonwebtoken";
import { execFile } from "node:child_process";
import { db } from "./db.js";

const app = express();
app.use(express.json());

app.get("/api/products", async (req, res) => {
  const search = req.query.q;
  const rows = await db.query("SELECT * FROM products WHERE name LIKE ?", [`%${search}%`]);
  res.json(rows);
});

app.post("/api/login", async (req, res) => {
  const user = await db.findUser(String(req.body.email), String(req.body.password));
  if (!user) return res.status(401).json({ error: "Wrong email or password" });
  const token = jwt.sign({ id: user.id }, "demo-shop-signing-secret");
  res.json({ token });
});

app.get("/api/export", (req, res) => {
  execFile("tar", ["czf", "/tmp/export.tgz", "./exports"], () => res.json({ ok: true }));
});

app.get("/go", (req, res) => res.redirect(req.query.next));

app.listen(3000);
