SET search_path=hotel,public;
INSERT INTO room_categories(code,name) VALUES ('standard','Стандарт'),('family','Семейный');
INSERT INTO features(code,name,scope,value_type,unit) VALUES
 ('parking','Парковка','hotel','boolean',NULL),
 ('wifi','Wi-Fi','hotel','boolean',NULL),
 ('highlight','Особенность','hotel','text',NULL),
 ('area','Площадь','room','number','м²'),
 ('bed','Кровати','room','text',NULL),
 ('equipment','Оснащение','room','text',NULL);
INSERT INTO landmarks(name,latitude,longitude) VALUES
 ('Каменная лестница',47.2094,38.9356),
 ('Театр имени А. П. Чехова',47.2129,38.9176),
 ('Вокзал Таганрог-1',47.2403,38.9011);
INSERT INTO comparison_rules(version,rules,is_current) VALUES
 (1,'{"currency":"RUB","min_hotels":2,"max_hotels":5,"unknown":"explicit","price":"min_total","distance":"straight_line","criteria":["price","parking","cancel","distance"]}',true);
