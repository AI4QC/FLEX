 # Project_Electrolyte_Generate
 ## A Simple Molecular_Generate_Way by Surge
  
  We aim to identify fluorinated electrolyte molecules with superior electrochemical properties through high-throughput screening.
  
  Using the open-source isomer generator Surge (_https://github.com/StructureGenerator/surge.git_), the script **Molecular_generate.py** first generated a series of Surge-acceptable molecular structures containing CHOF groups. These were then batch-input into Surge (via **Surge_Smile_Molecular_Generate.py**) to produce a set of corresponding SMILE-formatted molecular formulas. Due to large memory requirements, the output was automatically compressed into an archive.
