7.4.3.8. Yazılım tabanlı depolama sistemi, sistemdeki disk aşınmasını tespit edebilmelidir. Bir disk tasarlanan aşınma derecesine ulaştığında, sistemdeki birden fazla diskin ömrünün sonuna ulaştıktan sonra aynı anda arızalanmasını önlemek amacıyla diskin GÇ'si, diskin yıpranmasını ve önceden yeniden yapılandırılmasını sağlamak için artırılabilmelidir.
7.4.3.9. Yazılım tabanlı depolama sistemi, SSD önbelleği işlevi ile depolama performansını artırabilmeli ve yazma önbelleği için düğüm (node) arızası korumasını desteklemelidir. Bir düğüm (node) arızalandığında veya çöktüğünde yazma önbelleğindeki veriler kaybedilmemelidir.
7.4.3.10. Yazılım tabanlı depolama sistemi, verilerin otomatik yük dengelemesini desteklemelidir.

# 7.4.4. Kayıt Cihazı Blok Tabanlı Depolama Özellikleri:
7.4.4.1. Yazılım tabanlı depolama sistemi, dağıtılmış blok hizmetleri kapsamında ISCSI ve RBD blok depolama protokollerini desteklemelidir.
7.4.4.2. Yazılım tabanlı depolama sistemi thick ve thin provisioning özelliklerini desteklemelidir.
7.4.4.3. Yazılım tabanlı depolama sistemi, dağıtılmış blok hizmetleri kapsamında anlık görüntü (snapshot) ve yazılabilir anlık görüntü (writable snapshot) oluşturmasını desteklemelidir.
7.4.4.4. Yazılım tabanlı depolama sistemi, hibrit disk bölümleme özelliklerini desteklemelidir. Kümedeki (cluster) tüm SSD diskler, yüksek performanslı uygulama gereksinimlerini karşılamak için düğümler (node) arasında hızlı depolama havuzu olarak kullanılabilmeli ve tüm SATA diskler, düşük performans ve büyük kapasiteli uygulama gereksinimlerini karşılamak için düğümler (node) arasında yavaş depolama havuzu olarak kullanılabilmelidir.

# 7.4.5. Kayıt Cihazı Dosya Depolama Özellikleri:
7.4.5.1. Yazılım tabanlı depolama sistemi, dosya depolama, FTP, CIFS, NFS ve HTTP gibi protokolleri desteklemelidir. İzin yönetimi, anlık görüntü yönetimi (WORM), paylaşılan dizin yönetimi vb. dahil olmak üzere çeşitli NAS katma değerli hizmetlerini destekleyebilmelidir. NAS hizmetleri, yüksek kullanılabilirlik ve yük dengelemeyi desteklemek için birden fazla hizmet düğümü (node) kullanabilmelidir. Bu şartname kapsamında Dosya Depolama Özellikleri için lisans istenmemektedir.

# 7.4.6. Nesne Tabanlı Depolama Özellikleri:
7.4.6.1. Yazılım tabanlı depolama sistemi, obje tabanlı depolama özelliklerini desteklemelidir. S3 ve Swift arayüzleriyle uyumlu olmalıdır ve http veya CLI aracılığıyla yönetilebilmelidir. Bu şartname kapsamında Nesne Tabanlı Depolama Özellikleri için lisans istenmemektedir.
7.4.6.2. Yazılım tabanlı depolama sistemi, nesneleri sorgulamayı, oluşturmayı, değiştirmeyi, silmeyi ve kopyalamayı, parça yüklemeyi ve indirmeyi, nesne yaşam döngüsü yönetimini desteklemelidir.
7.4.6.3. Yazılım tabanlı depolama sistemi, kullanıcı izinlerini, erişim kontrolünü, kullanıcılar ve paketler (bucket) için kota yönetimini desteklemelidir.
7.4.6.4. Yazılım tabanlı depolama sistemi, nesnelerin çoklu sürüm yönetimini yapabilmelidir. Nesnelerin yanlışlıkla silinmesi durumunda, veriler geçmiş versiyonları aracılığıyla geri yüklenebilmelidir.

# 7.4.7. Kayıt Cihazı Sunucu Donanımı Özellikleri
7.4.7.1. Kayıt Cihazı; en az en az 6 (altı) aşağıda minimum özellikleri yazan sunuculardan oluşması gerekmektedir.