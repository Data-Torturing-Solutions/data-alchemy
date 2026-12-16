// Mermaid diagrams in the Assize palette (see styles/index.css). Node classes in slides.md (classDef) add the
// stage colours: staging = Assize blue, intermediate = purple, marts = gold, seeds = green.
import { defineMermaidSetup } from '@slidev/types'

export default defineMermaidSetup(() => ({
  theme: 'base',
  fontFamily: '"Jost Variable", Jost, "Century Gothic", "Avenir Next", system-ui, sans-serif',
  themeVariables: {
    darkMode: true,
    background: '#12203c',
    fontFamily: '"Jost Variable", Jost, "Century Gothic", "Avenir Next", system-ui, sans-serif',
    fontSize: '16px',
    primaryColor: '#1b2d50',
    primaryTextColor: '#ecebe7',
    primaryBorderColor: '#c9992c',
    secondaryColor: '#26395f',
    secondaryTextColor: '#ecebe7',
    secondaryBorderColor: '#7d89a3',
    tertiaryColor: '#0a1326',
    tertiaryTextColor: '#ecebe7',
    tertiaryBorderColor: '#4b5874',
    lineColor: '#b9bfcc',
    textColor: '#ecebe7',
    mainBkg: '#1b2d50',
    nodeBorder: '#c9992c',
    clusterBkg: '#0a1326',
    clusterBorder: '#4b5874',
    edgeLabelBackground: '#12203c',
  },
}))
