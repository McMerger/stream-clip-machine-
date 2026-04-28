# Java Distributor Service - Dockerfile
# Multi-stage build with Maven

# Build stage
FROM maven:3.9-eclipse-temurin-21 AS builder

WORKDIR /build

# Copy pom.xml first for dependency caching
COPY pom.xml .
RUN mvn dependency:go-offline -B

# Copy source code
COPY src/ ./src/

# Build JAR
RUN mvn package -DskipTests -B

# Runtime stage
FROM eclipse-temurin:21-jre-alpine

WORKDIR /app

# Copy JAR from builder
COPY --from=builder /build/target/*.jar app.jar

# Create clips directory
RUN mkdir -p /app/clips

# Expose port
EXPOSE 8002

# Run
CMD ["java", "-jar", "app.jar"]
