require('dotenv').config();
const express = require('express');
const mongoose = require('mongoose');
const cors = require('cors');

const productRoutes = require('./routes/productRoutes');
const clientRoutes = require('./routes/clientRoutes');

const app = express();
const PORT = process.env.PORT || 3001;

app.use(cors());
app.use(express.json());

let dbError = null;
let dbDetail = null;
let dbPromise = null;

// En Vercel la funcion se congela entre pedidos: la conexion se espera dentro de cada pedido
function connectDB() {
  if (mongoose.connection.readyState === 1) return Promise.resolve();
  if (!dbPromise) {
    dbPromise = mongoose.connect(process.env.MONGODB_URI, { serverSelectionTimeoutMS: 15000, bufferCommands: false })
      .then(() => { dbError = null; dbDetail = null; console.log(`✅ MongoDB Conectado exitosamente`); })
      .catch(err => {
        dbError = err.message;
        try { dbDetail = [...err.reason.servers.entries()].map(([h, d]) => h + ': ' + (d.error ? (d.error.message || String(d.error)) : d.type)); } catch (e) {}
        console.error(`❌ Error conectando a MongoDB: ${err.message}`);
        dbPromise = null;
        throw err;
      });
  }
  return dbPromise;
}

app.use('/api', async (req, res, next) => {
  if (req.path === '/health') return next();
  try { await connectDB(); next(); }
  catch (err) { res.status(503).json({ error: 'No se pudo conectar a la base de datos' }); }
});

app.get('/api/health', async (req, res) => {
  let bases = null;
  try { await connectDB(); const r = await mongoose.connection.db.admin().listDatabases(); bases = r.databases.map(d => ({ nombre: d.name, mb: Math.round(d.sizeOnDisk / 1048576) })); } catch (e) {}
  res.json({ base: mongoose.connection.name, bases, db: ['desconectado','conectado','conectando','desconectando'][mongoose.connection.readyState], error: dbError, detalle: dbDetail, uriDefinida: !!process.env.MONGODB_URI });
});

app.use('/api/products', productRoutes);
app.use('/api/clients', clientRoutes);

app.get('/', (req, res) => {
  res.send('🚀 API de Distribuidora Rapel está funcionando!');
});

if (!process.env.VERCEL) {
  app.listen(PORT, () => {
    console.log(`🌍 Servidor corriendo en http://localhost:${PORT}`);
  });
}

module.exports = app;
