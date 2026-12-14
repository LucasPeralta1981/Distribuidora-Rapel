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
mongoose.connect(process.env.MONGODB_URI, { serverSelectionTimeoutMS: 8000 })
  .then(() => { dbError = null; console.log(`✅ MongoDB Conectado exitosamente`); })
  .catch(err => { dbError = err.message; console.error(`❌ Error conectando a MongoDB: ${err.message}`); });

app.use('/api/products', productRoutes);
app.use('/api/clients', clientRoutes);

app.get('/api/health', (req, res) => {
  res.json({ db: ['desconectado','conectado','conectando','desconectando'][mongoose.connection.readyState], error: dbError, uriDefinida: !!process.env.MONGODB_URI });
});

app.get('/', (req, res) => {
  res.send('🚀 API de Distribuidora Rapel está funcionando!');
});

if (!process.env.VERCEL) {
  app.listen(PORT, () => {
    console.log(`🌍 Servidor corriendo en http://localhost:${PORT}`);
  });
}

module.exports = app;
