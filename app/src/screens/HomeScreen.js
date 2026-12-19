import React, { useState } from 'react';
import { 
  StyleSheet, 
  View, 
  Text, 
  ScrollView, 
  TouchableOpacity, 
  Image,
  FlatList,
  ActivityIndicator,
  Alert
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Header from '../components/Header';
import RockCard from '../components/RockCard';
import { useScanHistory } from '../services/ScanHistoryContext';
import { useUserProfile } from '../services/UserProfileContext';

const recognizedRockData = [
  {
    id: 'recognized-1',
    name: 'Quartzito Wakanda',
    image: require('../assets/images/quartzito-wakanda.jpg'),
    category: 'Quartzito',
    rating: 4.5,
  },
  {
    id: 'recognized-2',
    name: 'Granito Branco Itaúnas',
    image: require('../assets/images/granito-branco-itaunas.jpg'),
    category: 'Granito',
    rating: 4.5,
  },
  {
    id: 'recognized-3',
    name: 'Granito Cinza Castelo',
    image: require('../assets/images/granito-cinza-castelo.jpg'),
    category: 'Granito',
    rating: 4.5,
  },
  {
    id: 'recognized-4',
    name: 'Quartzito Perla',
    image: require('../assets/images/quartzito-perla.jpg'),
    category: 'Quartzito',
    rating: 4.5,
  },
  {
    id: 'recognized-5',
    name: 'Quartzito Verde Gaya',
    image: require('../assets/images/quartzito-verde-gaya.jpg'),
    category: 'Quartzito',
    rating: 4.5,
  },
  {
    id: 'recognized-6',
    name: 'Granito Preto Via Láctea',
    image: require('../assets/images/granito-preto-via-lactea.jpg'),
    category: 'Granito',
    rating: 4.5,
  },
  {
    id: 'recognized-7',
    name: 'Mármore Arabescato',
    image: require('../assets/images/marmore-arabescato.jpg'),
    category: 'Mármore',
    rating: 4.5,
  },
  {
    id: 'recognized-8',
    name: 'Mármore Matarazzo',
    image: require('../assets/images/mármore-matarazzo.jpg'),
    category: 'Mármore',
    rating: 4.5,
  },
];

// Componente para exibir as estrelas
const RatingStars = ({ rating }) => {
  const fullStars = Math.floor(rating);
  const hasHalfStar = rating % 1 !== 0;
  const emptyStars = 5 - Math.ceil(rating);
  
  return (
    <View style={styles.ratingContainer}>
      {[...Array(fullStars)].map((_, i) => (
        <Ionicons key={`full_${i}`} name="star" size={16} color="#FFD700" />
      ))}
      {hasHalfStar && (
        <Ionicons name="star-half" size={16} color="#FFD700" />
      )}
      {[...Array(emptyStars)].map((_, i) => (
        <Ionicons key={`empty_${i}`} name="star-outline" size={16} color="#FFD700" />
      ))}
    </View>
  );
};

const HomeScreen = ({ navigation }) => {
  const [activeTab, setActiveTab] = useState('catalog');
  const { userProfile } = useUserProfile();
  
  // Usar o contexto de histórico
  const { scanHistory, isLoading, removeScanFromHistory, clearHistory } = useScanHistory();

  // Função para navegar para a tela de escaneamento
  const navigateToScan = () => {
    navigation.navigate('Scan');
  };

  const handleRockPress = (rock) => {
    navigation.navigate('Result', {
      rockName: rock.name,
      image: rock.image,
      confidence: null,
      source: null,
      feedbackChoice: null,
      fromScan: false,
      fromCatalog: true,
      fromHistory: false
    });
  };
  
  const handleHistoryItemPress = (item) => {
    navigation.navigate('Result', {
      rockName: item.name,
      image: item.image,
      confidence: item.confidence,
      feedbackChoice: item.feedbackChoice,
      source: item.source,
      fromScan: false,
      fromCatalog: false,
      fromHistory: true
    });
  };

  const renderRockGrid = (rocks) => (
    <View style={styles.rockGrid}>
      {rocks.map((rock) => (
        <View key={rock.id} style={styles.rockCardWrapper}>
          <RockCard
            name={rock.name}
            image={rock.image}
            category={rock.category}
            rating={rock.rating}
            onPress={() => handleRockPress(rock)}
            containerStyle={styles.gridRockCard}
          />
        </View>
      ))}
    </View>
  );

  const handleDeleteScan = async (itemId) => {
    if (!itemId) {
      console.error('ID inválido para exclusão:', itemId);
      return;
    }
    const success = await removeScanFromHistory(itemId);
    if (!success) {
      console.error('Falha ao remover item do histórico:', itemId);
    }
  };

  const handleClearHistory = async () => {
    if (!scanHistory || scanHistory.length === 0) return;
    const success = await clearHistory();
    if (!success) {
      console.error('Falha ao limpar histórico');
    }
  };

  const renderHistoryItem = ({ item }) => {
    // Determinar a fonte da imagem
    let imageSource;
    try {
      if (item.image) {
        if (typeof item.image === 'object' && item.image.uri) {
          imageSource = { uri: item.image.uri };
        } else if (typeof item.image === 'string') {
          imageSource = { uri: item.image };
        } else {
          imageSource = item.image;
        }
      } else {
        imageSource = require('../assets/images/granito-preto-sao-gabriel.jpg');
      }
    } catch {
      imageSource = require('../assets/images/granito-preto-sao-gabriel.jpg');
    }

    return (
      <View style={styles.historyItem}>
        <TouchableOpacity 
          style={styles.historyContent}
          onPress={() => handleHistoryItemPress(item)}
        >
          <Image source={imageSource} style={styles.historyImage} />
          <View style={styles.historyInfo}>
            <Text style={styles.historyName}>{item.name}</Text>
            <View style={{ flexDirection: 'row', alignItems: 'center' }}>
              <Text style={styles.historyDate}>{item.date}</Text>
              {item.confidence !== undefined && item.confidence !== null && (
                <Text style={{ fontSize: 13, color: '#2E7D32', fontWeight: '600', marginLeft: 8 }}>
                  • {item.confidence}%
                </Text>
              )}
            </View>
          </View>
          <Ionicons name="chevron-forward" size={24} color="#666" />
        </TouchableOpacity>
        
        <TouchableOpacity
          style={styles.deleteButton}
          activeOpacity={0.6}
          onPress={() => handleDeleteScan(item.id, item.name)}
        >
          <Ionicons name="trash-outline" size={22} color="#ff3b30" />
        </TouchableOpacity>
      </View>
    );
  };

  const renderHistory = () => {
    if (isLoading) {
      return (
        <View style={styles.emptyState}>
          <ActivityIndicator size="large" color="#2E7D32" />
          <Text style={styles.emptyStateText}>Carregando histórico...</Text>
        </View>
      );
    }
    
    if (!scanHistory || scanHistory.length === 0) {
      return (
        <View style={styles.emptyState}>
          <Ionicons name="scan-outline" size={64} color="#ccc" />
          <Text style={styles.emptyStateText}>Nenhum escaneamento encontrado</Text>
          <TouchableOpacity 
            style={styles.scanButton}
            onPress={navigateToScan}
          >
            <Text style={styles.scanButtonText}>Escanear Agora</Text>
          </TouchableOpacity>
        </View>
      );
    }
    
    return (
      <FlatList
        data={scanHistory}
        renderItem={renderHistoryItem}
        keyExtractor={(item, index) => item.id ? String(item.id) : `history-${index}`}
        contentContainerStyle={styles.historyList}
        showsVerticalScrollIndicator={false}
      />
    );
  };

  return (
    <SafeAreaView style={styles.container}>
      <Header title="StoneScan" />
      
      {userProfile && (
        <View style={styles.userBanner}>
          <View style={styles.userInfo}>
            <Text style={styles.greetingText}>Olá, {userProfile.name ? userProfile.name.split(' ')[0] : 'Usuário'}! 👋</Text>
            <Text style={styles.userRoleText}>
              {userProfile.isRockProfessional ? 'Especialista em Rochas' : 'Entusiasta'}
            </Text>
          </View>
          <TouchableOpacity 
            style={styles.editProfileButton}
            onPress={() => navigation.navigate('Register')}
            activeOpacity={0.7}
          >
            <Ionicons name="person-circle-outline" size={18} color="#2E7D32" />
            <Text style={styles.editProfileText}>Meu Perfil</Text>
          </TouchableOpacity>
        </View>
      )}

      <View style={styles.tabContainer}>
        <TouchableOpacity 
          style={[styles.tab, activeTab === 'catalog' && styles.activeTab]}
          onPress={() => setActiveTab('catalog')}
        >
          <Text style={[styles.tabText, activeTab === 'catalog' && styles.activeTabText]}>Catálogo</Text>
        </TouchableOpacity>
        <TouchableOpacity 
          style={[styles.tab, activeTab === 'history' && styles.activeTab]}
          onPress={() => setActiveTab('history')}
        >
          <Text style={[styles.tabText, activeTab === 'history' && styles.activeTabText]}>Histórico</Text>
        </TouchableOpacity>
      </View>

      {activeTab === 'catalog' ? (
        <ScrollView
          style={styles.catalogScroll}
          contentContainerStyle={styles.catalogContent}
          showsVerticalScrollIndicator={false}
          nestedScrollEnabled
        >
          <Text style={styles.sectionTitle}>Rochas reconhecidas pelo StoneScan</Text>
          <Text style={styles.sectionSubtitle}>
            Rochas identificadas pelo nosso sistema de reconhecimento.
          </Text>
          {renderRockGrid(recognizedRockData)}
        </ScrollView>
      ) : (
        <View style={styles.contentContainer}>
          <View style={styles.historyHeader}>
            <Text style={styles.sectionTitle}>Escaneamentos Recentes</Text>
            {scanHistory && scanHistory.length > 0 && (
              <TouchableOpacity 
                style={styles.clearButton}
                activeOpacity={0.6}
                onPress={handleClearHistory}
              >
                <Ionicons name="trash-outline" size={18} color="#ff3b30" />
                <Text style={styles.clearButtonText}>Limpar tudo</Text>
              </TouchableOpacity>
            )}
          </View>
          
          {renderHistory()}
        </View>
      )}
    </SafeAreaView>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#f5f5f5',
  },
  tabContainer: {
    flexDirection: 'row',
    marginHorizontal: 16,
    marginTop: 16,
    borderRadius: 8,
    backgroundColor: '#e0e0e0',
    padding: 4,
  },
  tab: {
    flex: 1,
    paddingVertical: 12,
    alignItems: 'center',
    borderRadius: 6,
  },
  activeTab: {
    backgroundColor: '#fff',
  },
  tabText: {
    fontSize: 16,
    fontWeight: '500',
    color: '#666',
  },
  activeTabText: {
    color: '#2E7D32',
    fontWeight: '600',
  },
  contentContainer: {
    flex: 1,
    paddingHorizontal: 16,
    paddingTop: 16,
  },
  catalogScroll: {
    flex: 1,
  },
  catalogContent: {
    paddingHorizontal: 16,
    paddingTop: 16,
    paddingBottom: 32,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    marginBottom: 12,
    color: '#333',
  },
  sectionSubtitle: {
    fontSize: 13,
    color: '#666',
    marginTop: -6,
    marginBottom: 12,
  },
  rockGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
  },
  rockCardWrapper: {
    width: '48%',
    marginBottom: 12,
  },
  gridRockCard: {
    width: '100%',
    marginRight: 0,
  },
  historyHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 12,
  },
  clearButton: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 6,
    paddingHorizontal: 10,
    borderRadius: 16,
    backgroundColor: '#ffebee',
  },
  clearButtonText: {
    fontSize: 14,
    color: '#ff3b30',
    marginLeft: 4,
    fontWeight: '500',
  },
  historyList: {
    paddingBottom: 100,
  },
  historyItem: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#fff',
    borderRadius: 12,
    marginBottom: 12,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 2,
    overflow: 'hidden',
  },
  historyContent: {
    flexDirection: 'row',
    alignItems: 'center',
    flex: 1,
    padding: 12,
  },
  historyImage: {
    width: 60,
    height: 60,
    borderRadius: 8,
    marginRight: 12,
  },
  historyInfo: {
    flex: 1,
  },
  historyName: {
    fontSize: 16,
    fontWeight: '600',
    color: '#333',
    marginBottom: 4,
  },
  historyDate: {
    fontSize: 14,
    color: '#666',
  },
  deleteButton: {
    width: 50,
    alignSelf: 'stretch',
    backgroundColor: '#ffebee',
    alignItems: 'center',
    justifyContent: 'center',
  },
  emptyState: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    paddingBottom: 50,
  },
  emptyStateText: {
    fontSize: 16,
    color: '#666',
    marginTop: 16,
    marginBottom: 24,
  },
  scanButton: {
    backgroundColor: '#2E7D32',
    paddingHorizontal: 24,
    paddingVertical: 12,
    borderRadius: 8,
  },
  scanButtonText: {
    color: '#fff',
    fontSize: 16,
    fontWeight: '600',
  },
  ratingContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 4,
  },
  userBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: '#fff',
    marginHorizontal: 16,
    marginTop: 12,
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: '#e8e8e8',
  },
  userInfo: {
    flex: 1,
  },
  greetingText: {
    fontSize: 15,
    fontWeight: 'bold',
    color: '#222',
  },
  userRoleText: {
    fontSize: 12,
    color: '#2E7D32',
    fontWeight: '500',
    marginTop: 2,
  },
  editProfileButton: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#E8F5E9',
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 16,
  },
  editProfileText: {
    fontSize: 12,
    fontWeight: '600',
    color: '#2E7D32',
    marginLeft: 4,
  },
});

export default HomeScreen;
