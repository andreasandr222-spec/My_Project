SPARK ARENA - δικές σου εικόνες και ήχοι (προαιρετικά)
=====================================================

Το παιχνίδι ζωγραφίζει και "παίζει" τα πάντα μόνο του. Αν θέλεις, βάλε δικά σου αρχεία
με τα παρακάτω ονόματα. Αν κάποιο λείπει, χρησιμοποιείται το αρχικό.

Πού τα βάζεις:
  - Όταν παίζεις από τον κώδικα:  σε αυτόν τον φάκελο (assets/).
  - Όταν παίζεις το .exe:          φτιάξε φάκελο assets/ ΔΙΠΛΑ στο .exe (ίδια δομή).
                                   Αυτά έχουν προτεραιότητα - δεν χρειάζεται νέο build.

ΕΙΚΟΝΕΣ (PNG, με διάφανο φόντο όπου χρειάζεται)
  images/characters/<id>.png   ένας χαρακτήρας, να κοιτάει ΔΕΞΙΑ (π.χ. ember_scout.png).
                               Τα id είναι στο characters.json. Καλό μέγεθος: 128x128.
  images/tiles/ground.png      έδαφος (64x64)
  images/tiles/water.png       νερό (64x64)
  images/tiles/wall.png        τοίχος (64x76 - λίγο ψηλότερος για "3D")
  images/tiles/steel.png       ατσάλινος τοίχος (64x76)
  images/tiles/crate.png       κουτί (64x76)
  images/tiles/bush.png        θάμνος (76x82)
  images/menu_bg.png           φόντο κεντρικού μενού (1280x720)

ΗΧΟΙ (.ogg, .wav ή .mp3)
  sounds/music_menu            μουσική μενού (παίζει σε loop)
  sounds/music_battle          μουσική αγώνα (παίζει σε loop)
  sounds/shoot, shoot_heavy, hit, hurt, super, explode, death, break, gem, coin, kick,
         goal, win, lose, click, move, back, box, unlock, countdown, error

Τα αρχικά .wav φτιάχτηκαν από το synth.py (python synth.py τα ξαναφτιάχνει).
