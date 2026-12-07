/** Colores y grosores de los cauces por orden de Strahler (compartidos por el mapa y el panel). */
export const ORDER_COLORS = ['#9fd3e6', '#5fb3d4', '#2b8cbe', '#136c9e', '#0a4f7a', '#05304a', '#021d2e']
/** En la paleta oscura el orden mayor es el más luminoso, para que destaque sobre el fondo. */
export const ORDER_COLORS_DARK = ['#2f6f8c', '#3c90b6', '#4cb3dc', '#6fd0ef', '#a3e6f8', '#d2f5fd', '#ffffff']
export const isDarkTheme = () => typeof document !== 'undefined' && document.documentElement.dataset.theme === 'dark'
export const orderColor = (order: number, dark = isDarkTheme()) => {
  const palette = dark ? ORDER_COLORS_DARK : ORDER_COLORS
  return palette[Math.min(palette.length, Math.max(1, order)) - 1]
}
export const orderWeight = (order: number) => 0.9 + order * 0.85
