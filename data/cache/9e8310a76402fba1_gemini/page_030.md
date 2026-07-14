7.4.2.17. Sanallaştırma yazılımı, sanal makinenin anlık görüntüsünü (snapshot) alabilmelidir. Sanal makine disk dosyalarını ve bellek durumu bilgilerini imaj dosyalarına kaydetmek için manuel ve zamanlanmış anlık görüntülerin (snapshot) alınmasını desteklemelidir.

7.4.2.18. Sanallaştırma yazılımı, yerleşik bir yedekleme modülüne sahip olmalıdır. Ayrıca yedekleme yazılımını yüklemeden, sanal makinelerin tam (full), artımlı (incremental) ve diferansiyel (differential) yedeklerini alabilmelidir. Otomatik yedekleme politikaları zamana göre (güne, haftaya veya aya göre) ayarlanabilmelidir.

7.4.2.19. Sanallaştırma yazılımı, esnek olarak kaynakları artırabilmeli veya azaltabilmelidir. İş hacmi büyüdüğünde, iş ihtiyaçlarını karşılamak için sanal makine CPU'su, belleği, bağlantı sayısı, disk GÇ ve diğer parametrelere dayalı olarak sanal makineleri dinamik olarak artırabilmeli ve iş hacmi azaldığında sana makineleri dinamik olarak silebilmelidir. Bu özellik için lisans gerekiyor ise bu şartname kapsamında temin edilmesi istenmemektedir.

7.4.2.20. Sanallaştırma yazılımı, sanal makine disklerindeki kalan verilerin güvenli bir şekilde silinmesini desteklemelidir. Sanal makine imhasından sonra kalan fiziksel disklerin neden olduğu hassas veri sızıntısını önleyebilmelidir. Sanal makine belleğindeki kalan verilerin güvenli bir şekilde silebilmelidir.

### 7.4.3. Kayıt Cihazı Yazılım Tabanlı Depolama Sistemi:

7.4.3.1. Yazılım tabanlı depolama sistemi, işlemci (CPU) bazlı kalıcı lisanslama modeline sahip olmalıdır. Abonelik veya kiralama modeline sahip lisanslama modelleri kabul edilmeyecektir.

7.4.3.2. Yazılım tabanlı depolama sistemi, hiperbütünleşik yönetim yazılımı tarafından yönetilen, fiziksel sunucuların sabit disklerini kullanarak oluşturulan dağıtık bir depolama kaynak havuzu mimarisine sahip olmalıdır. Bu sayede sanallaştırma platformunda, klasik denetleyici mimarisine sahip depolama ünitelerinin kullanılmasına gerek kalmamalıdır.

7.4.3.3. Her bir düğüm (node), sanallaştırmayı ve üç depolama işlevini aynı anda destekleyebilmelidir. Dağıtılmış blok, nesne ve dosya depolama hizmetlerini sağlanabilmelidir. Nesne ve dosya hizmetleri hiperbütünleşik sistem üreticisi tarafından geliştirilmiş olmalıdır. Sanal makinelerde çalıştırılarak oluşturulan nesne ve dosya hizmetleri kabul edilmeyecektir. Bu şartname kapsamında sadece dağıtılmış blok hizmeti teklif edilecektir.

7.4.3.4. Disklerin kolay değiştirilebilmesi için disk değiştirme sihirbazı bulunmalıdır. Grafik ve sihirbaz arayüzü sağlanmalı ve sabit disklerin çalışırken değiştirilmesi desteklenmelidir.

7.4.3.5. Yazılım tabanlı depolama sistemi, veri güvenliğini sağlamak için çoklu kopyalama mekanizması kullanmalıdır. Depolama düğümlerinde (node) bağımsız etkin yedek disk kullanılmamalıdır. Depolama yazılımı, verileri kaydetmek için fiziksel sabit diski en fazla 4 MB'lık parçalara bölmelidir.

7.4.3.6. Yazılım tabanlı depolama sistemi, aynı verinin birden fazla kopyasını (2-6 arası kopya) depolama için farklı disklere/düğümlere dağıtılabilmeli, böylece kopyalar arasında güçlü bir veri tutarlılığı sağlamalı, birden fazla kopya için hata toleransı desteklenmeli ve kopya sayısı, hiyerarşik verileri destekleyerek depolama havuzuna göre esnek bir şekilde ayarlanabilmelidir.

7.4.3.7. Yazılım tabanlı depolama sistemi, esnek yedeklilik stratejisine gerek olması durumunda, sabit disk havuzu (grupları) için hem 2 kopya hem de 3 kopya stratejilerini aynı anda desteklemelidir.