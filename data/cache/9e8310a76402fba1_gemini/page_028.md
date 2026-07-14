# 7.4. Tip-3 Kayıt Cihazı
## 7.4.1. Genel Özellikler
7.4.1.1. Teklif edilen çözüm, veri işleme ve depolama görevlerini tek bir platformda birleştiren ve tek bir noktadan yönetilebilen bütünleşik donanım ve yazılım bileşenlerini içerecektir. Ayrı ayrı sunucu, depolama ağı ve depolama bileşenlerinden oluşan teklifler dikkate alınmayacaktır
7.4.1.2. Kayıt cihazı, yazılım ve donanımın entegre olduğu bir çözüm olmalıdır. Yazılım ve donanım aynı üreticiye ait olmalıdır. Yazılım ve donanım en az 3 yıl üretici garantisine sahip olmalıdır.
7.4.1.3. Kayıt cihazına ait yazılımlar üzerinde çalışacağı donanımların özelliklerine göre lisanslanarak teslim edilecektir.
7.4.1.4. Kayıt cihazı üzerindeki her düğüm (node), yönetim yazılımıyla birlikte gelmelidir. Cihaz açıldıktan sonra düğüm (node) olarak görev yapmak için bunlardan herhangi birinde oturum açılabilmelidir.
7.4.1.5. Kayıt cihazı üzerindeki sanallaştırma yazılımı fabrikada yüklenmiş olmalıdır.
7.4.1.6. Kayıt cihazı üzerindeki işlem (compute) ve depolama (storage) yazılımı doğrudan donanım (bare-metal) üzerinde çalışmalıdır. Sanal sunucu kullanılarak oluşturulan çözümler kabul edilmeyecektir.
7.4.1.7. Kayıt cihazı yönetim platformu aktif yedekliliği desteklemelidir.
7.4.1.8. Kayıt cihazı sağlık durumunu hızlı bir şekilde kontrol etmek için sağlık denetimi (genel sağlık durumu, küme sağlık durumu, depolama sağlık durumu, ağ sağlık durumu, alarm bilgileri durumu kontrolleri) yapılabilmelidir.
7.4.1.9. Kayıt cihazı platformu üzerinden, fiziksel sunucuların güç kaynağı, fan, sıcaklık sensörü, CPU, bellek ve sabit disk bilgileri izlenebilmelidir.
7.4.1.10. Kayıt cihazı platformu, sektörün ana akım işletim sistemlerini, genel bulut platformlarını ve sanallaştırma platformlarını (VMware, Huawei, Sangfor, H3C) destekleyen yerleşik çevrimiçi p2v ve v2v geçiş araçlarına sahip olmalıdır.
7.4.1.11. Kayıt cihazı tek veya çift sayıda düğüm (node) ekleyerek büyümeyi desteklemelidir.
7.4.1.12. Kayıt cihazı, planlama ve karar verme için veri desteği sağlayarak, sanal makine ve fiziksel sunucu kaynak kullanım geçmişinin tek tıkla analizini yapabilmelidir.
7.4.1.13. Kayıt cihazı, depolama alanındaki faydasız imaj dosyalarının tek tıkla analizini yapabilmelidir. Kaynak kullanımını iyileştirebilmek ve yatırımı korumak için bu dosyaları tek tıkla temizleyebilmeli ve depolama alanı serbest bırakabilmelidir.
7.4.1.14. Kayıt cihazı, küme (cluster), fiziksel sunucu ve sanal makine yapılandırmasının ve durum bilgilerinin tek tıkla Excel ve PDF formatlarında dışa aktarılmasını desteklemelidir.
7.4.1.15. Kayıt cihazı, tek tıkla sanal makinenin belirtilen geri yükleme noktasına geri yüklenmesini desteklemelidir.
7.4.1.16. Kayıt cihazı, dağıtılmış sanal güvenlik duvarlarının oluşturulmasını desteklemeli ve sanal makinelerin sanal ağ kartlarına dayalı olarak güvenlik duvarları oluşturulabilmelidir. Sanal makineler farklı fiziksel düğümler (node) arasında geçiş yaparken güvenlik politikaları da taşınabilmelidir.
7.4.1.17. Kayıt cihazı, yönetici sistem işlem loglarının, yönetici kaynak erişim davranışlarının, sunucu ve depolama gibi fiziksel kaynakların yerel konfigürasyon işlemlerinin denetlenmesini desteklemelidir. Denetim kapsamı; olay nesnesi, içerik açıklaması, sonuç, zaman, risk düzeyi, tür, gibi alanları içermelidir.
7.4.2. Kayıt Cihazı Sanallaştırma Yazılımı: