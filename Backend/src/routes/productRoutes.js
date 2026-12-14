const express = require('express');
const router = express.Router();
const multer = require('multer');
const { getAllProducts, uploadProducts, scrapeImpotools } = require('../controllers/ProductController');

const requireAdmin = require('../middleware_admin');

const upload = multer({ storage: multer.memoryStorage() });

router.get('/', getAllProducts);
router.post('/upload', requireAdmin, upload.single('file'), uploadProducts);
router.post('/scrape/impotools', requireAdmin, scrapeImpotools);

module.exports = router;
