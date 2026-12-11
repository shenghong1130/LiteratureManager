import {defineConfig} from '@playwright/test';
export default defineConfig({
 testDir:'./tests/browser',outputDir:'../../tmp/playwright-summary',
 workers:1,timeout:90000,reporter:'list',
 use:{baseURL:'http://127.0.0.1:8000',channel:'msedge',headless:true,
  viewport:{width:1440,height:1000},screenshot:'only-on-failure',trace:'off'}
});
