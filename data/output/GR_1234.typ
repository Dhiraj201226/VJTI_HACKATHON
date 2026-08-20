
#set page(
  paper: "a4",
  margin: (top: 15mm, bottom: 20mm, left: 20mm, right: 20mm),
  footer: [
    #set align(right)
    Page #counter(page).display() of #context counter(page).final().first()
  ]
)
#set text(font: "Mangal", size: 11pt, fallback: true)
#set par(justify: true)

// Centered Logo
#align(center)[
  #image("../logo.png", width: 2cm)
]

#v(0.5em)

// Right aligned subject block
#align(right)[
  #box(width: 50%, align(left)[
    #set text(weight: "bold")
    Test
  ])
]

#v(0.5em)

// Centered Government / Department Header
#align(center)[
  #text(size: 16pt, weight: "bold")[GOVERNMENT OF MAHARASHTRA] \
  #v(0.2em)
  #text(size: 12pt, weight: "bold")[Education] \
  #v(0.2em)
  #text(weight: "bold")[Government Resolution No.: 1234] \
  #v(0.2em)
  Hutatma Rajguru Chowk, Madam Cama Road, \
  Mantralaya, Mumbai-400 032 \
  #text(weight: "bold")[Date: 2026-08-02]
]

#v(0.5em)
#box([
  #text(weight: "bold", underline(true))[Reference :]
  #h(0.5em) Ref 1\nRef 2
])

#v(1em)
#text(weight: "bold")[Resolution :]

#v(0.5em)
#h(2em) Body 1\nBody 2

#v(0.8em)
Clause 1

#v(1em)
*Financial Implications:* None

#v(1em)
*Implementation:* None

#v(1em)
#align(center)[
  By order and in the name of the Governor of Maharashtra,
]

#v(0.5em)

#align(right)[
  #box(width: 40%, align(left)[
    #text(size: 8pt)[
      Digitally signed by Signed \
      Date: 2026-08-02 \
    ]
    #v(0.5em)
    #h(2em) #text(weight: "bold")[(Signed)] \
    #h(1.5em) #text(weight: "bold")[Officer]
  ])
]

#v(1em)
#text(weight: "bold")[Copy To,] \
#h(1.5em) 1) Copy 1

#v(2em)
#text(weight: "bold")[Government Resolution No.: 1234]
#v(0.3em)
#line(length: 100%, stroke: 1.5pt)
#v(1em)


