import { defineConfig } from 'astro/config';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  server: {
    port: 8143,
    host: true,
  },
  preview: {
    port: 8143,
    host: true,
  },
  build: {
    assets: 'assets',
    inlineStylesheets: 'never',
  },
  vite: { plugins: [tailwindcss()] }
});


