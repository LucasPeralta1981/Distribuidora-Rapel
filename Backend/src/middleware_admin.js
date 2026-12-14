// Protege rutas de administración. Enviar la clave en el header "x-admin-key".
// En el código solo se guarda el hash SHA-256; la clave está en la bóveda de Lucas.
// Si se define ADMIN_KEY en Vercel, esa clave tiene prioridad.
const crypto = require('crypto');
const ADMIN_KEY_HASH = 'dd24d7781a910c2a603b58e882c2ce4d64b14965cf6ea5675b13ba93350a35f9';

module.exports = function requireAdmin(req, res, next) {
  const key = req.get('x-admin-key') || '';
  const hash = crypto.createHash('sha256').update(key).digest('hex');
  const ok = process.env.ADMIN_KEY ? key === process.env.ADMIN_KEY : hash === ADMIN_KEY_HASH;
  if (!ok) return res.status(401).json({ error: 'No autorizado' });
  next();
};
