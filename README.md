 # Project_Electrolyte_Generate
 ## A Simple Molecular_Generate_Way by Surge
  
  We aim to identify fluorinated electrolyte molecules with superior electrochemical properties through high-throughput screening.
  
  Using the open-source isomer generator Surge(_McKay, B.D., Yirik, M.A. & Steinbeck, C. Surge: a fast open-source chemical graph generator. J Cheminform 14, 24 (2022). https://doi.org/10.1186/s13321-022-00604-9_), the script **Molecular_generate.py** first generated a series of Surge-acceptable molecular structures containing CHOF groups. These were then batch-input into Surge (via **Surge_Smile_Molecular_Generate.py**) to produce a set of corresponding SMILE-formatted molecular formulas. Due to large memory requirements, the output was automatically compressed into an archive.
