// Backend/src/controllers/ProductController.js
const path = require('path');
const Product = require(path.join(__dirname, '../models/Product.model'));

const ExcelJS = require('exceljs');

// 1. Obtener todos los productos
exports.getAllProducts = async (req, res) => {
  try {
    const products = await Product.find({ isActive: true });
    res.json(products);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
};

// 2. Carga Masiva desde Excel (actualiza por SKU si ya existe)
// Columnas: 1 SKU, 2 Nombre, 3 Categoría, 4 Costo, 5 Venta, 6 Stock, 7 Imagen (opcional), 8 URL proveedor (opcional), 9 IVA % (opcional), 10 Activo SI/NO (opcional)
exports.uploadProducts = async (req, res) => {
  try {
    if (!req.file) return res.status(400).json({ error: 'No se subió archivo.' });

    const workbook = new ExcelJS.Workbook();
    await workbook.xlsx.load(req.file.buffer);
    const worksheet = workbook.worksheets[0];

    const val = (row, i) => { const v = row.getCell(i).value; return (v && typeof v === 'object' && 'result' in v) ? v.result : v; };
    const ops = [];
    worksheet.eachRow((row, rowNumber) => {
      if (rowNumber === 1) return;
      const sku = val(row, 1); if (!sku) return;
      const img = val(row, 7); const url = val(row, 8);
      const doc = {
        sku: String(sku), name: String(val(row, 2)), category: String(val(row, 3)),
        priceCost: Number(val(row, 4)), priceSale: Number(val(row, 5)), stock: Number(val(row, 6)) || 0, isActive: true
      };
      if (img) doc.images = [String(img)];
      if (url) doc.providerUrl = String(url);
      const iva = val(row, 9); if (iva !== null && iva !== undefined && iva !== '') doc.taxRate = Number(iva);
      const act = val(row, 10); if (act) doc.isActive = String(act).toUpperCase() !== 'NO';
      ops.push({ updateOne: { filter: { sku: doc.sku }, update: { $set: doc }, upsert: true } });
    });

    const result = await Product.bulkWrite(ops, { ordered: false });
    res.status(201).json({ message: `Éxito. ${ops.length} productos procesados.`, nuevos: result.upsertedCount, actualizados: result.modifiedCount });
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
};

// 3. Scraping desde impotools
exports.scrapeImpotools = async (req, res) => {
  console.log('Iniciando scraping...');
  const puppeteer = require('puppeteer');
  const browser = await puppeteer.launch({ headless: 'new' });
  const page = await browser.newPage();
  
  try {
    await page.goto('https://impotools.com.ar/ecommerce', { waitUntil: 'networkidle2', timeout: 60000 });
    
    // NOTA: Los selectores (.product-item, etc.) DEBEN coincidir con la web real.
    // Inspecciona la web para obtener los selectores correctos.
    const products = await page.evaluate(() => {
      const items = [];
      // Ejemplo genérico, ajusta los selectores según la web real
      document.querySelectorAll('.product-card, .item, .producto').forEach(el => {
        const nameEl = el.querySelector('h3, .name, .title');
        const priceEl = el.querySelector('.price, .cost');
        const skuEl = el.querySelector('.sku');
        const linkEl = el.querySelector('a');

        if (nameEl && priceEl) {
          items.push({
            name: nameEl.innerText.trim(),
            sku: skuEl ? skuEl.innerText.trim() : `SKU-${Date.now()}-${Math.random()}`,
            priceSale: parseFloat(priceEl.innerText.replace('$', '').replace('.', '').replace(',', '.').trim()),
            providerUrl: linkEl ? linkEl.href : ''
          });
        }
      });
      return items;
    });

    console.log(`Encontrados ${products.length} productos.`);
    
    // Guardar o actualizar productos
    for (const p of products) {
      await Product.findOneAndUpdate(
        { providerUrl: p.providerUrl || p.sku },
        { ...p, category: 'herramientas', priceCost: p.priceSale * 0.7, stock: 10 }, // Lógica simple de costo
        { upsert: true, new: true }
      );
    }

    res.json({ success: true, count: products.length, data: products });
  } catch (error) {
    console.error(error);
    res.status(500).json({ error: 'Error en scraping: ' + error.message });
  } finally {
    await browser.close();
  }
};
