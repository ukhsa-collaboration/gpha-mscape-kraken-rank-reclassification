FROM anaconda/miniconda:latest

RUN 
    conda config --add channels bioconda && \
    conda config --add channels conda-forge && \
    conda config --remove channels defaults && \
    conda config --set channel_priority strict && \
    conda install python>=3.14.10 taxonkit

ADD . /app
WORKDIR /app
RUN pip install .

CMD ["classify run-reclassification"]
