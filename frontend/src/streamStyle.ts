/** Colores y grosores de los cauces por orden de Strahler (compartidos por el mapa y el panel). */
export const ORDER_COLORS = ['#9fd3e6', '#5fb3d4', '#2b8cbe', '#136c9e', '#0a4f7a', '#05304a', '#021d2e']
export const orderColor = (order: number) => ORDER_COLORS[Math.min(ORDER_COLORS.length, Math.max(1, order)) - 1]
export const orderWeight = (order: number) => 0.9 + order * 0.85
