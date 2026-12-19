module.exports = ({ config }) => {
  const isDevelopment = process.env.APP_VARIANT === 'development';

  return {
    ...config,
    plugins: [
      ...(config.plugins || []),
      'expo-asset',
      'expo-build-properties',
      ['react-native-share', { android: [], ios: [] }],
    ],
    name: isDevelopment ? `${config.name} Dev` : config.name,
    android: {
      ...config.android,
      package: isDevelopment
        ? `${config.android.package}.dev`
        : config.android.package,
    },
  };
};
