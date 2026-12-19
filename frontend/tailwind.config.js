/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        wl: {
          bg: '#F6F1E7',          // Soft warm beige canvas
          secondary: '#FFFDF9',   // Clean ivory card surface
          panel: '#EFE7D8',       // Subtle warm sand panel
          panelHover: '#E6DCC8',  // Sand hover
          border: '#DFD3BE',      // Soft beige border
          navy: '#0F2340',        // Classic deep navy
          navyHover: '#1B365D',   // Lighter navy hover
          accent: '#142D52',      // Primary Navy accent
          gold: '#B68D40',        // Warm sand/gold accent
          violet: '#5A4A8A',      // Calm muted indigo-plum for delegated/escalated
          success: '#1B7A54',     // Crisp forest green
          warning: '#9A6312',     // Warm amber-bronze
          danger: '#A6323B',      // Classic muted crimson
          text: '#132642',        // Deep navy ink
          muted: '#4B5E7A',       // Readable slate navy
          subtle: '#6E7C8F',      // Soft label slate
        },
      },
      fontFamily: {
        sans: ['Inter', 'Manrope', 'DM Sans', 'system-ui', 'sans-serif'],
        display: ['Manrope', 'DM Sans', 'Inter', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
